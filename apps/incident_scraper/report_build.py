"""Build incidents.xlsx + report.html from the scrape store."""
from __future__ import annotations
import argparse
import json
import logging
from datetime import date, datetime
from pathlib import Path

import incident_scraper                 # for APP_VERSION; __init__ imports nothing back
from .analysis import slices as _slices
from .analysis.store_reader import load_records, load_change_log
from .report import pseudonymize as _ps
from .report.context import build_context
from .report.excel_writer import write_workbook
from .report.html_dashboard import write_html

log = logging.getLogger("incident_scraper")


class EmptyScopeError(Exception):
    """The requested scope contains no incidents, so there is nothing to report.
    Raised before anything is written, so a previous good report survives."""


def _in_scope(record, scope: str) -> bool:
    return scope in _slices.slice_keys_for_record(record)


def build_report(output_dir, *, generated_at, version=None,
                 pseudonymize=False, weights=None, reason_weights=None,
                 sentiment_weights=None, today=None, scope="all") -> dict:
    output_dir = Path(output_dir)
    today = today or date.today().isoformat()
    # Resolve from the single source rather than defaulting to a literal: the old
    # signature said version="1.0.1" and went stale the moment APP_VERSION moved.
    version = version or incident_scraper.APP_VERSION
    scope = scope or "all"
    scope_label = _slices.label_for(scope)

    records = load_records(output_dir)
    change_log = load_change_log(output_dir)

    if scope != _slices.ALL_KEY:
        keep = {str(r.get("incident_id")) for r in records if _in_scope(r, scope)}
        records = [r for r in records if str(r.get("incident_id")) in keep]
        change_log = [e for e in change_log if str(e.get("incident_id")) in keep]

    if not records:
        # ASCII only: this message reaches print() in main(), and an em dash
        # crashes under a legacy console code page (e.g. cp437) with a
        # UnicodeEncodeError instead of the intended clean error + exit 2.
        raise EmptyScopeError(
            f"No incidents created in {scope_label} - nothing to report.")

    if pseudonymize:
        mapping = _ps.build_map(records)
        _ps.write_key(output_dir, mapping)
        records = _ps.apply(records, mapping)
        change_log = _ps.apply_change_log(change_log, mapping)

    ctx = build_context(records, change_log, generated_at=generated_at, version=version,
                        pseudonymized=pseudonymize, today=today, weights=weights,
                        reason_weights=reason_weights,
                        sentiment_weights=sentiment_weights, scope=scope)

    xlsx = output_dir / "incidents.xlsx"
    html = output_dir / "report.html"
    # Build both artifacts beside the originals, then swap them in only once BOTH
    # have been written. v1.0.1 deleted the old files up front, so a failure part
    # way through (disk full, permission error, an openpyxl error on odd data) left
    # NEITHER the old nor the new report - strictly worse than doing nothing, and
    # in direct contradiction of this module's promise that a good report survives a
    # failed build. The empty-scope guard above covers a refused scope; this covers
    # a write that blows up.
    tmp_xlsx = xlsx.with_name(xlsx.name + ".tmp")
    tmp_html = html.with_name(html.name + ".tmp")
    try:
        write_workbook(tmp_xlsx, ctx)
        write_html(tmp_html, ctx)
        # Path.replace is atomic on the same volume. The two renames are not atomic
        # as a pair, but the exposure shrinks from a whole build to two syscalls.
        tmp_xlsx.replace(xlsx)
        tmp_html.replace(html)
    finally:
        for tmp in (tmp_xlsx, tmp_html):
            try:
                tmp.unlink()            # no-op once replace() has consumed it
            except FileNotFoundError:
                pass
    log.info("Wrote %s", xlsx.name)
    log.info("Wrote %s", html.name)

    manifest = output_dir / "last_report.json"
    payload = {"generated_at": generated_at, "scope": scope,
               "scope_label": scope_label, "records": ctx["kpis"]["total"],
               "version": version, "html": str(html), "xlsx": str(xlsx)}
    try:
        manifest.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    except OSError as exc:
        # The report itself is written; a missing manifest only degrades the GUI's
        # last-report bar to its mtime fallback, so this must not fail the build.
        log.warning("could not write %s: %s", manifest.name, exc)

    return {"xlsx": str(xlsx), "html": str(html), "total": ctx["kpis"]["total"],
            "scope": scope, "scope_label": scope_label,
            "generated_at": generated_at, "manifest": str(manifest)}


def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    ap = argparse.ArgumentParser(description="Build the incident report (xlsx + html)")
    ap.add_argument("--output", default="output")
    ap.add_argument("--version", default=None,
                    help="defaults to the packaged APP_VERSION")
    ap.add_argument("--scope", default="all",
                    help="all | YYYY | YYYY-MM | YYYY-MM-DD")
    ap.add_argument("--pseudonymize", action="store_true",
                    help="replace client names with codes in the outputs")
    args = ap.parse_args(argv)
    try:
        res = build_report(args.output,
                           generated_at=datetime.now().isoformat(timespec="seconds"),
                           version=args.version,      # None -> resolved to APP_VERSION
                           pseudonymize=args.pseudonymize, scope=args.scope)
    except EmptyScopeError as exc:
        print(f"Error: {exc}")
        return 2
    print(f"Wrote {res['xlsx']}")
    print(f"Wrote {res['html']}")
    print(f"Incidents: {res['total']} (scope: {res['scope_label']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
