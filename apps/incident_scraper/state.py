"""Change-detecting incident store. Per-incident JSON records under data/, a
compact hash-indexed state file under state/ (journaled for crash safety), and an
append-only change log capturing field-level diffs across runs."""
from __future__ import annotations
import json
import logging
import os
from pathlib import Path
from .normalize import content_hash, _VOLATILE

log = logging.getLogger("incident_scraper")

class IncidentStore:
    def __init__(self, data_dir: Path):
        self.root = Path(data_dir)
        self.data_dir = self.root / "data"
        self.state_dir = self.root / "state"
        self.state_file = self.state_dir / "scraped_incidents.json"
        self.journal = self.state_file.with_name(self.state_file.name + ".journal")
        self.change_log = self.state_dir / "change_log.jsonl"
        self.state: dict[str, dict] = {}

    def load(self) -> None:
        try:
            if self.state_file.exists():
                self.state = json.loads(self.state_file.read_text(encoding="utf-8"))
        except Exception:
            # Preserve the unreadable file for recovery instead of silently
            # discarding history; the journal (below) is still replayed.
            try:
                backup = self.state_file.with_name(self.state_file.name + ".corrupt")
                os.replace(self.state_file, backup)
                log.warning("state file unreadable; backed up to %s and starting "
                            "empty (journal will be replayed)", backup.name)
            except Exception:
                pass
            self.state = {}
        try:
            if self.journal.exists():
                for ln in self.journal.read_text(encoding="utf-8").splitlines():
                    if ln.strip():
                        row = json.loads(ln)
                        self.state[row["incident_id"]] = row["meta"]
        except Exception:
            pass

    def classify(self, record: dict) -> str:
        iid = str(record["incident_id"])
        h = content_hash(record)
        prev = self.state.get(iid)
        if prev is None:
            return "new"
        return "unchanged" if prev.get("hash") == h else "updated"

    def _diff_fields(self, iid: str, record: dict) -> None:
        old_path = self.data_dir / f"incident_{iid}.json"
        try:
            old = json.loads(old_path.read_text(encoding="utf-8"))
        except Exception:
            return
        skip = set(_VOLATILE)
        run_date = record.get("_run_date", "")
        lines = []
        for k, new_v in record.items():
            if k in skip or k.startswith("_"):
                continue
            old_v = old.get(k)
            if old_v != new_v:
                lines.append(json.dumps({"incident_id": iid, "field": k,
                    "old": old_v, "new": new_v, "detected_at": run_date},
                    ensure_ascii=False))
        if lines:
            # NOTE: a crash between this append and the state-journal write in
            # upsert() can, on the next run, re-append an identical diff. Plan 2
            # must dedupe identical change-log rows on read.
            self.state_dir.mkdir(parents=True, exist_ok=True)
            with self.change_log.open("a", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")

    def upsert(self, record: dict, run_date: str) -> str:
        iid = str(record["incident_id"])
        classification = self.classify(record)
        record = dict(record)
        record["_run_date"] = run_date
        if classification == "updated":
            self._diff_fields(iid, record)

        prev = self.state.get(iid, {})

        meta = {
            "hash": content_hash(record),
            "portal_id": record.get("portal_id"),
            "status": record.get("status"),
            "created_on": record.get("created_date"),
            "first_seen": prev.get("first_seen", run_date),
            "last_seen": run_date,
            "last_changed": run_date if classification != "unchanged"
                            else prev.get("last_changed", run_date),
        }

        # persist the full record (with computed fields, minus internal keys)
        out = {k: v for k, v in record.items() if not k.startswith("_")}
        out["content_hash"] = meta["hash"]
        out["first_seen"] = meta["first_seen"]
        out["last_seen"] = meta["last_seen"]
        out["scraped_at"] = run_date
        self.data_dir.mkdir(parents=True, exist_ok=True)
        (self.data_dir / f"incident_{iid}.json").write_text(
            json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

        self.state[iid] = meta
        self.state_dir.mkdir(parents=True, exist_ok=True)
        with self.journal.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"incident_id": iid, "meta": meta}) + "\n")
        return classification

    def flush(self) -> None:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        tmp = self.state_file.with_name(self.state_file.name + ".tmp")
        tmp.write_text(
            json.dumps(self.state, indent=2, ensure_ascii=False, sort_keys=True),
            encoding="utf-8")
        os.replace(tmp, self.state_file)          # atomic on same volume
        self.journal.write_text("", encoding="utf-8")
