"""Unified CLI entrypoint for EFNAI Index Engine V9.1.0.1 (`python3 -m python_tools`)."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import __version__
from .batch_renamer import batch_rename_directory, emit_rename_scripts, rollback_from_manifest
from .cloud_intake import ingest_cloud_folder, ingest_eml
from .ledger import LedgerStore
from .package_builder import build_case_package
from .policy import (
    RETENTION_STATES,
    SLOTS,
    PolicyError,
    build_filename,
    disambiguate,
    load_default_taxonomy,
    load_v8_legal_pack,
    parse_name,
    sanitize,
    validate,
)
from .scheduler import generate_schedule_template, run_governance_audit
from .search_index import ArchiveSearchIndex, analyze_policy_anomalies
from .watcher import watch_inbox


def _print_json(data: Any) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def run_selftest() -> Dict[str, Any]:
    """Executes an end-to-end self-verification of every module in ``python_tools``."""
    checks: List[Dict[str, Any]] = []

    def _rec(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    tax = load_default_taxonomy()
    master_count = sum(len(v) for v in tax.values())
    _rec("master_taxonomy_166", master_count == 166, f"count={master_count}")

    ext_tax, added = load_v8_legal_pack(tax)
    _rec("v8_legal_pack_28", added == 28 and "EYES" in ext_tax["privs"], f"added={added}")

    sample = {
        "date": "2024.03.11",
        "cs": "SmithVWong",
        "type": "TRAN",
        "type2": "NA",
        "title": "DepositionOfWong",
        "ver": "FINAL",
        "priv": "PRIV",
        "priv2": "NA",
        "origin": "OPPS",
        "origin2": "NA",
        "author": "RWilliams",
        "id": "FILE00000001",
    }
    fn = build_filename(sample, "pdf")
    parsed = parse_name(fn, tax)
    _rec("canonical_roundtrip", parsed["__conformant"] and parsed["__extension"] == "pdf", fn)

    overflow = dict(sample, title="A" * 38)
    ov_res = validate(overflow, tax)
    _rec("title_overflow_not_truncated", not ov_res["ok"] and ov_res["errors"][0]["code"] == "TITLE_OVERFLOW")

    na_primary = dict(sample, type="NA")
    _rec("na_rejected_in_primary", not validate(na_primary, tax)["ok"])

    dis = disambiguate(sample, [{"parts": sample}])
    _rec("part2_no_hyphen", dis["changed"] and dis["parts"]["title"] == "DepositionOfWongPart2")

    with tempfile.TemporaryDirectory(prefix="efnai-selftest-") as td:
        tmp = Path(td)
        store = LedgerStore(tmp / "ledger.json")
        row = store.commit_record(sample, {"oldName": "raw.pdf", "extension": "pdf", "fileHash": "a" * 64})
        store.set_retention_state(row["id"], "UNDER_HOLD", "Self-test legal hold")
        hold_blocked = False
        try:
            store.set_retention_state(row["id"], "VOIDED", "Must fail under INV-RET-01")
        except PolicyError as err:
            hold_blocked = err.code == "HOLD_LOCK"
        _rec("retention_hold_lock", hold_blocked)
        _rec("chains_verify", store.verify_all()["ok"])

        idx = ArchiveSearchIndex(":memory:")
        idx.rebuild(store.ledger, store.get_retention_map())
        hits = idx.search(text="DepositionOfWong", retention="UNDER_HOLD")
        idx.close()
        _rec("fts5_search", len(hits) == 1 and hits[0]["id"] == row["id"])

        pkg = build_case_package(store, tmp / "pkg.zip", matter="SmithVWong")
        _rec("case_package_zip", pkg["exhibitCount"] == 1 and Path(pkg["zipPath"]).is_file())

    passed = sum(1 for c in checks if c["ok"])
    return {"version": __version__, "passed": passed, "total": len(checks), "ok": passed == len(checks), "checks": checks}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python3 -m python_tools", description=f"EFNAI Index Engine V{__version__} CLI")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_val = sub.add_parser("validate", help="Parse and validate a V9.1.0.1 canonical filename")
    p_val.add_argument("filename")
    p_val.add_argument("--v8-legal", action="store_true", help="Include the 28-code V8 Litigation & Discovery pack")

    p_con = sub.add_parser("construct", help="Construct and optionally commit a canonical V9.1.0.1 filename")
    for k in SLOTS:
        if k != "id":
            p_con.add_argument(f"--{k}", default="")
    p_con.add_argument("--ext", default="")
    p_con.add_argument("--ledger", default="", help="Optional LedgerStore JSON path to commit into")

    p_br = sub.add_parser("batch-rename", help="Dry-run or execute batch renaming on a directory")
    p_br.add_argument("directory")
    p_br.add_argument("--ledger", required=True)
    p_br.add_argument("--execute", action="store_true", help="Execute renames (default is dry-run)")
    p_br.add_argument("--source", default="USER.NA")
    p_br.add_argument("--context", default="")
    p_br.add_argument("--case", default="")
    p_br.add_argument("--author", default="Operator")
    p_br.add_argument("--rollback-manifest", default="")
    p_br.add_argument("--emit-scripts", default="", help="Optional directory to write rename.sh/.ps1/.bat/undo-rename.sh")

    p_rb = sub.add_parser("rollback", help="Rollback a prior batch rename from its rollback manifest")
    p_rb.add_argument("manifest")
    p_rb.add_argument("--no-verify-hash", action="store_true")

    p_w = sub.add_parser("watch", help="Watch an inbox directory and archive/quarantine files")
    p_w.add_argument("--inbox", required=True)
    p_w.add_argument("--archive", required=True)
    p_w.add_argument("--ledger", required=True)
    p_w.add_argument("--quarantine", default="")
    p_w.add_argument("--once", action="store_true")
    p_w.add_argument("--poll", type=float, default=1.5)
    p_w.add_argument("--source", default="USER.NA")
    p_w.add_argument("--context", default="")
    p_w.add_argument("--case", default="")
    p_w.add_argument("--author", default="Operator")

    p_ci = sub.add_parser("cloud-intake", help="Ingest an .eml file or cloud-synced folder")
    p_ci.add_argument("target")
    p_ci.add_argument("--ledger", required=True)
    p_ci.add_argument("--provider", default="gdrive")
    p_ci.add_argument("--context", default="")
    p_ci.add_argument("--case", default="")
    p_ci.add_argument("--author", default="Operator")
    p_ci.add_argument("--extract-attachments", default="")

    p_s = sub.add_parser("search", help="Search the ledger using SQLite FTS5 + facets")
    p_s.add_argument("--ledger", required=True)
    p_s.add_argument("--text", default="")
    p_s.add_argument("--cs", default="")
    p_s.add_argument("--type", default="")
    p_s.add_argument("--priv", default="")
    p_s.add_argument("--origin", default="")
    p_s.add_argument("--retention", default="")
    p_s.add_argument("--date-from", default="")
    p_s.add_argument("--date-to", default="")
    p_s.add_argument("--hash-prefix", default="")

    p_an = sub.add_parser("anomalies", help="Run the 7-category governance anomaly scan")
    p_an.add_argument("--ledger", required=True)

    p_ret = sub.add_parser("retention", help="Append a hash-chained retention state transition (INV-RET-01)")
    p_ret.add_argument("--ledger", required=True)
    p_ret.add_argument("--id", required=True, dest="file_id")
    p_ret.add_argument("--state", required=True, choices=RETENTION_STATES)
    p_ret.add_argument("--reason", required=True)
    p_ret.add_argument("--operator", default="local-operator")

    p_pkg = sub.add_parser("package", help="Build a Case Package ZIP bundle")
    p_pkg.add_argument("--ledger", required=True)
    p_pkg.add_argument("--out", required=True)
    p_pkg.add_argument("--matter", default="")
    p_pkg.add_argument("--title", default="Evidentiary Chronology & Exhibit Packet")
    p_pkg.add_argument("--forum", default="")
    p_pkg.add_argument("--preparer", default="local-operator")
    p_pkg.add_argument("--notes", default="")
    p_pkg.add_argument("--source-dir", default="")

    p_ver = sub.add_parser("verify", help="Verify ledger, audit, and retention chains + anomalies")
    p_ver.add_argument("--ledger", required=True)
    p_ver.add_argument("--report", default="")

    p_sch = sub.add_parser("schedule", help="Generate a daily audit schedule template")
    p_sch.add_argument("kind", choices=("cron", "launchd", "systemd", "schtasks"))
    p_sch.add_argument("--repo-dir", default=".")
    p_sch.add_argument("--ledger", default="efnai-ledger.json")

    sub.add_parser("selftest", help="Run built-in end-to-end verification")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.cmd == "selftest":
            res = run_selftest()
            _print_json(res)
            return 0 if res["ok"] else 1

        if args.cmd == "validate":
            tax = load_default_taxonomy()
            if args.v8_legal:
                tax, _ = load_v8_legal_pack(tax)
            parsed = parse_name(args.filename, tax)
            val = validate(parsed, tax)
            _print_json({"parsed": parsed, "validation": val})
            return 0 if parsed["__conformant"] and val["ok"] else 1

        if args.cmd == "construct":
            parts = {k: sanitize(k, getattr(args, k, "")) for k in SLOTS if k != "id"}
            for sec in ("type2", "priv2", "origin2"):
                if not parts[sec]:
                    parts[sec] = "NA"
            if args.ledger:
                store = LedgerStore(args.ledger)
                row = store.commit_record(parts, {"extension": args.ext, "provenance": "cli-construct"})
                _print_json(row)
                return 0
            val = validate(parts)
            if not val["ok"]:
                _print_json(val)
                return 1
            fn = build_filename(parts, args.ext, placeholder=True)
            _print_json({"filename": fn, "parts": parts})
            return 0

        if args.cmd == "batch-rename":
            store = LedgerStore(args.ledger)
            res = batch_rename_directory(
                args.directory,
                store,
                dry_run=not args.execute,
                intake_source=args.source,
                intake_context=args.context,
                default_author=args.author,
                default_case=args.case,
                rollback_manifest_path=args.rollback_manifest or None,
            )
            if args.emit_scripts:
                scripts = emit_rename_scripts(store.ledger, args.emit_scripts)
                res["scripts"] = {k: str(v) for k, v in scripts.items()}
            _print_json(res)
            return 0

        if args.cmd == "rollback":
            res = rollback_from_manifest(args.manifest, verify_hash=not args.no_verify_hash)
            _print_json(res)
            return 0

        if args.cmd == "watch":
            store = LedgerStore(args.ledger)
            res = watch_inbox(
                args.inbox,
                args.archive,
                store,
                quarantine_dir=args.quarantine or None,
                once=args.once,
                poll_seconds=args.poll,
                intake_source=args.source,
                intake_context=args.context,
                default_author=args.author,
                default_case=args.case,
            )
            _print_json(res)
            return 0

        if args.cmd == "cloud-intake":
            store = LedgerStore(args.ledger)
            target = Path(args.target)
            if target.is_file() and target.suffix.lower() == ".eml":
                res = ingest_eml(
                    target,
                    store,
                    intake_context=args.context,
                    default_case=args.case,
                    default_author=args.author,
                    extract_attachments_to=args.extract_attachments or None,
                )
            else:
                res = ingest_cloud_folder(
                    target,
                    store,
                    provider=args.provider,
                    intake_context=args.context,
                    default_case=args.case,
                    default_author=args.author,
                )
            _print_json(res)
            return 0

        if args.cmd == "search":
            store = LedgerStore(args.ledger)
            idx = ArchiveSearchIndex(":memory:")
            try:
                idx.rebuild(store.ledger, store.get_retention_map())
                hits = idx.search(
                    text=args.text,
                    cs=args.cs,
                    type=args.type,
                    priv=args.priv,
                    origin=args.origin,
                    retention=args.retention,
                    date_from=args.date_from,
                    date_to=args.date_to,
                    hash_prefix=args.hash_prefix,
                )
            finally:
                idx.close()
            _print_json({"count": len(hits), "results": hits})
            return 0

        if args.cmd == "anomalies":
            store = LedgerStore(args.ledger)
            _print_json(analyze_policy_anomalies(store.ledger, store.queue, store.get_retention_map()))
            return 0

        if args.cmd == "retention":
            store = LedgerStore(args.ledger)
            entry = store.set_retention_state(args.file_id, args.state, args.reason, operator=args.operator)
            _print_json(entry)
            return 0

        if args.cmd == "package":
            store = LedgerStore(args.ledger)
            res = build_case_package(
                store,
                args.out,
                matter=args.matter or None,
                title=args.title,
                forum=args.forum,
                preparer=args.preparer,
                notes=args.notes,
                source_dir=args.source_dir or None,
            )
            _print_json(res)
            return 0

        if args.cmd == "verify":
            store = LedgerStore(args.ledger)
            report = run_governance_audit(store, out_json_path=args.report or None)
            _print_json(report)
            return 0 if report["chainsOk"] else 1

        if args.cmd == "schedule":
            sys.stdout.write(generate_schedule_template(args.kind, args.repo_dir, args.ledger))
            return 0
    except PolicyError as err:
        print(json.dumps({"error": err.code, "detail": err.detail}), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
