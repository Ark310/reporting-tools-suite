"""Persistent config — URL, username, DPAPI-encrypted password, four output folders."""
from __future__ import annotations

import base64
import json
import os
from dataclasses import dataclass
from pathlib import Path

import win32crypt  # type: ignore[import-not-found]


@dataclass
class Config:
    url: str = ""
    username: str = ""
    password: str = ""
    remember: bool = False
    output_folder_effort_pdf: str = ""
    output_folder_effort_excel: str = ""
    output_folder_momentum: str = ""
    output_folder_billing: str = ""
    # Set by load() when the file could not be used as-is: shown in the panel's
    # banner instead of silently resetting. Never written by save().
    load_error: str = ""
    # True when the file exists but could not be read (a lock, not corruption):
    # nothing is known about its contents, so it must not be written over.
    read_failed: bool = False


def default_config_path() -> Path:
    base = os.environ.get("LOCALAPPDATA", str(Path.home()))
    return Path(base) / "ReportDownloader" / "config.json"


def _encrypt(plaintext: str) -> str:
    if not plaintext:
        return ""
    blob = win32crypt.CryptProtectData(plaintext.encode("utf-8"), None, None, None, None, 0)
    return base64.b64encode(blob).decode("ascii")


def _decrypt(ciphertext_b64: str) -> str:
    if not ciphertext_b64:
        return ""
    blob = base64.b64decode(ciphertext_b64.encode("ascii"))
    _, plaintext = win32crypt.CryptUnprotectData(blob, None, None, None, 0)
    return plaintext.decode("utf-8")


def save(cfg: Config, path: Path | None = None) -> None:
    path = path or default_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "url": cfg.url,
        "username": cfg.username if cfg.remember else "",
        "password_encrypted": _encrypt(cfg.password) if cfg.remember else "",
        "remember": cfg.remember,
        "output_folder_effort_pdf": cfg.output_folder_effort_pdf,
        "output_folder_effort_excel": cfg.output_folder_effort_excel,
        "output_folder_momentum": cfg.output_folder_momentum,
        "output_folder_billing": cfg.output_folder_billing,
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def load(path: Path | None = None) -> Config:
    path = path or default_config_path()
    if not path.exists():
        return Config()
    try:
        data = path.read_bytes()
    except OSError as exc:
        # Left in place: a file OneDrive or antivirus is holding is fine once released.
        return Config(load_error=f"Report Downloader settings in {path} could not be read "
                                 f"({exc.__class__.__name__}). Save folders were not loaded.",
                      read_failed=True)
    try:
        raw = json.loads(data.decode("utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("not a JSON object")
    except ValueError:                      # JSONDecodeError and UnicodeDecodeError
        aside = path.with_name(path.name + ".corrupt")
        try:
            path.replace(aside)
            where = f"It was set aside as {aside.name}."
        except OSError:
            where = "It could not be moved aside."
        return Config(load_error=f"Report Downloader settings in {path} were unreadable. {where} "
                                 "Save folders were reset; choose them again on the Save folders tab.")
    load_error = ""
    try:
        password = _decrypt(raw.get("password_encrypted", ""))
    except Exception:
        password = ""
        load_error = ("The password saved by the old Report Downloader could not be decrypted "
                      "on this PC and was ignored. Sign-in now comes from Settings.")
    return Config(
        url=raw.get("url", ""),
        username=raw.get("username", ""),
        password=password,
        remember=bool(raw.get("remember", False)),
        output_folder_effort_pdf=raw.get("output_folder_effort_pdf", ""),
        output_folder_effort_excel=raw.get("output_folder_effort_excel", ""),
        output_folder_momentum=raw.get("output_folder_momentum", ""),
        output_folder_billing=raw.get("output_folder_billing", ""),
        load_error=load_error,
    )
