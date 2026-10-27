"""Bundle integrity check for the frozen build.

Two layers cover the program folder:

* **Manifest (compiled in).** It lists a SHA-256 and byte size for every shipped
  file that is known before the exe is compiled: the third-party DLLs and ``.pyd``
  extension modules Nuitka copies verbatim, the data files, assets, docs and a
  small fixed subset of the bundled Chromium (``chrome.exe`` / ``chrome.dll`` of
  each revision and the two helper exes). The manifest is stored obfuscated -- a
  zlib-compressed JSON blob XOR-streamed with a key-derived keystream -- so no
  filename or hash appears as plain text in the exe, and the key material and salt
  are kept as XOR-masked integer tuples reconstructed at runtime. This raises the
  bar for an attacker; it is obfuscation, not real secrecy.
* **Exe self-check (signed sidecar).** The exe's own bytes change when the manifest
  is baked in, so it cannot be in the manifest. A post-build step records the exe's
  size and SHA-256 in a sidecar, protected by an HMAC over the same key.

Nothing here deletes, writes or corrupts anything. The only outcome is a verdict
string. Runtime files Chromium drops inside ``ms-playwright/`` (``debug.log``,
Crashpad data, ...) are ignored entirely.

``verify_bundle`` returns ``None`` when the manifest is ``None`` (a source run) or
everything matches, otherwise the first failure kind: ``"missing"``, ``"changed"``
or ``"extra-code"``. The GUI-thread callers pass ``sample`` so startup stays fast;
the off-thread re-check hashes everything. It is made deliberately hard to bypass,
not impossible.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import zlib
from pathlib import Path

# Extensions the extra-code scan treats as executable code. A planted file with any
# of these that is not in the manifest is "extra-code".
CODE_EXTS = {".dll", ".pyd", ".exe", ".py", ".pth", ".pyc"}

# Everything under this folder is runtime-writable EXCEPT this fixed subset, which
# is pinned by hash in the manifest. Chromium rewrites nothing in this subset.
CHROMIUM_DIR = "ms-playwright"
CHROMIUM_CORE_NAMES = {"chrome.exe", "chrome.dll", "headless_shell.exe", "printdeps.exe"}

DEFAULT_EXE = "ContosoReportingSuite.exe"
DEFAULT_SIDECAR = "_bundle.sig"

# The HMAC-key salt, kept as XOR-masked integers so the literal never appears in the
# exe. The mask is sha256(bytes(seed)) computed at runtime (hashlib is not constant-
# folded by the compiler), so the salt is reconstructed, never stored in the clear.
_SALT_SEED = (236, 11, 126, 149, 123, 59, 61, 222, 30, 36, 0, 164)
_SALT_MASKED = (66, 210, 9, 26, 240, 82, 28, 189, 231, 59, 160, 31,
                148, 206, 31, 158, 238, 81, 27, 43)

_CHUNK = 1 << 20


# --- obfuscation helpers ------------------------------------------------------

def _xor_mask(data: bytes, seed) -> bytes:
    mask = hashlib.sha256(bytes(seed)).digest()
    return bytes(b ^ mask[i % len(mask)] for i, b in enumerate(data))


def _salt() -> bytes:
    return _xor_mask(bytes(_SALT_MASKED), _SALT_SEED)


def _derive_key(secret: bytes) -> bytes:
    return hashlib.sha256(secret + _salt()).digest()


def _keystream(key: bytes, n: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < n:
        out += hashlib.sha256(key + counter.to_bytes(8, "little")).digest()
        counter += 1
    return bytes(out[:n])


def _xor_stream(data: bytes, key: bytes) -> bytes:
    stream = _keystream(key, len(data))
    return bytes(b ^ stream[i] for i, b in enumerate(data))


# --- hashing ------------------------------------------------------------------

def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(_CHUNK), b""):
            h.update(block)
    return h.hexdigest()


def _sha256_tolerant(path: Path) -> str | None:
    """SHA-256 of a file; on a transient OSError (e.g. a momentary lock) retry once,
    then give up (return None) so a locked file is skipped, never treated as tamper."""
    for attempt in range(2):
        try:
            return _sha256(path)
        except OSError:
            if attempt == 0:
                continue
    return None


_MISSING = object()


def _stat_size(path: Path):
    """One stat per file. Returns the size, ``_MISSING`` if absent, or ``None`` on a
    transient error -- retried once so a momentary lock is skipped, not tripped."""
    for attempt in range(2):
        try:
            return path.stat().st_size
        except FileNotFoundError:
            if attempt == 0:
                continue
            return _MISSING
        except OSError:
            if attempt == 0:
                continue
            return None
    return None


def _rel(root: Path, p: Path) -> str:
    return p.relative_to(root).as_posix()


def _under_chromium(rel: str) -> bool:
    return rel == CHROMIUM_DIR or rel.startswith(CHROMIUM_DIR + "/")


def _is_chromium_core(name: str) -> bool:
    return name.lower() in CHROMIUM_CORE_NAMES


def included(root: Path, p: Path) -> bool:
    """True if a file should be hashed into the manifest. Excludes the exe (covered
    by the sidecar), the sidecar, and runtime-written ms-playwright files outside the
    fixed Chromium subset."""
    if not p.is_file():
        return False
    rel = _rel(root, p)
    if rel in (DEFAULT_EXE, DEFAULT_SIDECAR):
        return False
    if _under_chromium(rel):
        return _is_chromium_core(p.name)
    return True


def hmac_key(manifest: dict) -> bytes:
    """The HMAC/keystream key for a manifest (attached as ``_key`` after decode)."""
    key = manifest.get("_key")
    if key is None:
        key = _derive_key(manifest["_secret"])
    return key


# --- building (build script + tests) ------------------------------------------

def build_manifest(root: Path, *, exe_name: str = DEFAULT_EXE,
                   secret: bytes | None = None) -> dict:
    """Hash every included file under ``root`` into a manifest dict (no exe).

    ``files`` maps each relative path to ``[sha256, size]``. A random per-build
    secret derives the HMAC/keystream key.
    """
    secret = secret or secrets.token_bytes(24)
    files: dict[str, list] = {}
    for p in sorted(root.rglob("*")):
        if included(root, p):
            files[_rel(root, p)] = [_sha256(p), p.stat().st_size]
    return {
        "version": 1,
        "exe": exe_name,
        "sidecar": DEFAULT_SIDECAR,
        "files": files,
        "_secret": secret,
        "_key": _derive_key(secret),
    }


def _core(manifest: dict) -> dict:
    return {k: v for k, v in manifest.items() if not k.startswith("_")}


def encode_manifest(manifest: dict):
    """Return (blob, secret_masked, seed) for the generated _manifest.py.

    The manifest core is zlib-compressed then XOR-streamed with the key-derived
    keystream; the secret is XOR-masked with a random seed. Nothing readable
    (filenames, hashes, the secret) survives as plain text.
    """
    key = hmac_key(manifest)
    blob = _xor_stream(zlib.compress(json.dumps(_core(manifest)).encode("utf-8")), key)
    seed = secrets.token_bytes(16)
    secret_masked = _xor_mask(manifest["_secret"], seed)
    return blob, tuple(secret_masked), tuple(seed)


def decode_manifest(blob: bytes, secret_masked, seed) -> dict:
    """Reconstruct the manifest dict from the obfuscated _manifest.py data."""
    secret = _xor_mask(bytes(secret_masked), seed)
    key = _derive_key(secret)
    core = json.loads(zlib.decompress(_xor_stream(blob, key)).decode("utf-8"))
    core["_secret"] = secret
    core["_key"] = key
    return core


def write_sidecar(root: Path, manifest: dict) -> Path:
    """Record the exe's size + SHA-256, HMAC-signed, into the sidecar file."""
    exe = root / manifest["exe"]
    sha = _sha256(exe)
    size = exe.stat().st_size
    mac = hmac.new(hmac_key(manifest), f"{sha}:{size}".encode("utf-8"),
                   hashlib.sha256).hexdigest()
    sidecar = root / manifest["sidecar"]
    sidecar.write_text(f"{sha}\n{size}\n{mac}\n", encoding="utf-8")
    return sidecar


def render_module(manifest: dict) -> str:
    """The source of a generated ``_manifest.py`` (restored to the placeholder after
    the build). It holds only opaque bytes and integer tuples."""
    blob, secret_masked, seed = encode_manifest(manifest)
    return ('"""Generated bundle manifest -- do not edit. Opaque by design; restored\n'
            'to the MANIFEST = None placeholder after the build (build/nuitka_build.py)."""\n'
            "from __future__ import annotations\n\n"
            "from reporting_suite.security import integrity\n\n"
            f"_BLOB = {blob!r}\n"
            f"_SECRET = {secret_masked!r}\n"
            f"_SEED = {seed!r}\n\n"
            "MANIFEST = integrity.decode_manifest(_BLOB, _SECRET, _SEED)\n")


# --- verifying (runtime + tests) ----------------------------------------------

def _verify_exe(root: Path, manifest: dict, *, hash_exe: bool = True) -> str | None:
    exe = root / manifest["exe"]
    sidecar = root / manifest["sidecar"]
    if not sidecar.is_file():
        return "missing"
    try:
        lines = sidecar.read_text(encoding="utf-8").splitlines()
    except OSError:
        return "changed"
    if len(lines) < 3:
        return "changed"
    sha, size_s, mac = lines[0].strip(), lines[1].strip(), lines[2].strip()
    expected = hmac.new(hmac_key(manifest), f"{sha}:{size_s}".encode("utf-8"),
                        hashlib.sha256).hexdigest()
    if not hmac.compare_digest(mac, expected):
        return "changed"
    # One stat: size against the signed record (and existence).
    size = _stat_size(exe)
    if size is _MISSING:
        return "missing"
    if size is None:
        return None                          # transient lock: skip, never trip
    try:
        if size != int(size_s):
            return "changed"
    except ValueError:
        return "changed"
    # The full exe SHA-256 (52 MB) is deferred to the off-thread worker; the startup
    # check (hash_exe=False) trusts the size + signed record and leaves content to it.
    if hash_exe and _sha256_tolerant(exe) not in (sha, None):
        return "changed"
    return None


def _manifest_entry(value):
    """Accept both [sha, size] and a bare sha (older shape)."""
    if isinstance(value, (list, tuple)):
        return value[0], (value[1] if len(value) > 1 else None)
    return value, None


def verify_bundle(root: Path, manifest: dict | None = None, *,
                  max_bytes: int | None = None, sample: int | None = None,
                  hash_exe: bool = True, should_stop=None) -> str | None:
    """Return None if intact (or a source run), else the first failure kind.

    * Every manifest file's presence and size is always checked (one stat each).
    * ``max_bytes`` skips *hashing* files larger than that many bytes.
    * ``sample`` hashes only that many randomly chosen files (the GUI-thread checks
      use it to stay fast); without it, every eligible file is hashed.
    * ``hash_exe`` False verifies the exe by size + signed record only, leaving the
      full 52 MB exe SHA-256 to the off-thread worker (startup uses this).
    * ``should_stop`` is polled during the hash loop so a worker can abandon the
      scan cleanly when the app is quitting.
    """
    if manifest is None:
        from reporting_suite.security import _manifest
        manifest = _manifest.MANIFEST
    if manifest is None:
        return None

    root = Path(root)
    files: dict = manifest["files"]

    # Presence + size for every file (one stat each), collecting hash candidates.
    candidates: list[str] = []
    for rel, value in files.items():
        _, expected_size = _manifest_entry(value)
        size = _stat_size(root / rel)
        if size is _MISSING:
            return "missing"
        if size is None:
            continue                         # transient lock: skip, never trip
        if expected_size is not None and size != expected_size:
            return "changed"
        if max_bytes is not None and size > max_bytes:
            continue                         # deferred to the full background check
        candidates.append(rel)

    if sample is not None and len(candidates) > sample:
        candidates = secrets.SystemRandom().sample(candidates, sample)

    for rel in candidates:
        if should_stop is not None and should_stop():
            return None
        expected_sha, _ = _manifest_entry(files[rel])
        digest = _sha256_tolerant(root / rel)
        if digest is None:
            continue                         # transient lock: skip
        if digest != expected_sha:
            return "changed"

    verdict = _verify_exe(root, manifest, hash_exe=hash_exe)
    if verdict is not None:
        return verdict

    known = {k.lower() for k in files}
    known.add(manifest["exe"].lower())
    known.add(manifest["sidecar"].lower())
    # os.walk, pruning ms-playwright/ so the scan never descends the ~400 MB Chromium
    # tree (thousands of files). Everything there is either a manifest-pinned core
    # file, already checked above, or a runtime-written file we ignore by policy.
    for dirpath, dirnames, filenames in os.walk(root):
        if should_stop is not None and should_stop():
            return None
        rel_dir = Path(dirpath).relative_to(root)
        if rel_dir.parts and rel_dir.parts[0] == CHROMIUM_DIR:
            dirnames[:] = []
            continue
        if not rel_dir.parts and CHROMIUM_DIR in dirnames:
            dirnames.remove(CHROMIUM_DIR)     # don't descend into ms-playwright
        for name in filenames:
            if os.path.splitext(name)[1].lower() not in CODE_EXTS:
                continue
            rel = name if not rel_dir.parts else (rel_dir / name).as_posix()
            if rel.lower() not in known:
                return "extra-code"
    return None
