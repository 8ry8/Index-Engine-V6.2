"""Comprehensive stdlib unittest suite for python_tools (EFNAI V9.1.0.1)."""

from __future__ import annotations

import email.message
import json
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

from python_tools import (
    ARITY,
    GENESIS,
    RETENTION_STATES,
    SLOTS,
    TOTAL_FIELDS,
    LedgerStore,
    PolicyError,
    __version__,
    build_filename,
    build_name,
    detect_triggers,
    disambiguate,
    load_default_taxonomy,
    load_v8_legal_pack,
    next_id_full,
    parse_name,
    row_hash,
    sanitize,
    stable_stringify,
    validate,
)
from python_tools.__main__ import main as cli_main, run_selftest
from python_tools.batch_renamer import batch_rename_directory, emit_rename_scripts, rollback_from_manifest
from python_tools.cloud_intake import ingest_cloud_folder, ingest_eml
from python_tools.package_builder import build_case_package
from python_tools.policy import sha256_utf8
from python_tools.scheduler import generate_schedule_template, run_governance_audit
from python_tools.search_index import ArchiveSearchIndex, analyze_policy_anomalies
from python_tools.watcher import watch_inbox

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


def _sample(fid: str = "FILE00000001", **overrides):
    base = {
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
        "id": fid,
    }
    base.update(overrides)
    return base


class TestPolicyAndParity(unittest.TestCase):
    def test_version_and_taxonomy_counts(self):
        self.assertEqual(__version__, "9.1.0.1")
        tax = load_default_taxonomy()
        self.assertEqual(len(tax), 7)
        self.assertEqual(sum(len(v) for v in tax.values()), 166)
        merged, added = load_v8_legal_pack(tax)
        self.assertEqual(added, 28)
        self.assertIn("EYES", merged["privs"])
        self.assertIn("DEPO", merged["types"])
        # Idempotent second merge
        _, added2 = load_v8_legal_pack(merged)
        self.assertEqual(added2, 0)

    def test_ten_thousand_round_trips(self):
        tax = load_default_taxonomy()
        types = sorted(tax["types"].keys())
        types2 = sorted(tax["types2"].keys())
        privs = sorted(tax["privs"].keys())
        privs2 = sorted(tax["privs2"].keys())
        origins = sorted(tax["origins"].keys())
        origins2 = sorted(tax["origins2"].keys())
        vers = ["v01", "v02", "DRAFT", "FINAL", "REV", "EXE"]
        for i in range(10_000):
            parts = {
                "date": f"202{i % 6}.{(i % 12) + 1:02d}.{(i % 28) + 1:02d}",
                "cs": f"Matter{i % 97}",
                "type": types[i % len(types)],
                "type2": types2[i % len(types2)],
                "title": f"RecordTitle{i}",
                "ver": vers[i % len(vers)],
                "priv": privs[i % len(privs)],
                "priv2": privs2[i % len(privs2)],
                "origin": origins[i % len(origins)],
                "origin2": origins2[i % len(origins2)],
                "author": f"Author{i % 50}",
                "id": f"FILE{i + 1:08d}",
            }
            name = build_name(parts)
            self.assertEqual(len(name.split(".")), TOTAL_FIELDS)
            parsed = parse_name(name, tax)
            self.assertTrue(parsed["__conformant"])
            self.assertEqual(parsed["__arity"], ARITY)
            for slot in SLOTS:
                self.assertEqual(parsed[slot], parts[slot])

    def test_na_secondary_only_and_title_overflow_and_part2(self):
        tax = load_default_taxonomy()
        self.assertTrue(validate(_sample(), tax)["ok"])
        for primary in ("type", "priv", "origin"):
            res = validate(_sample(**{primary: "NA"}), tax)
            self.assertFalse(res["ok"])

        long_title = "VeryLongDocumentTitleExceedingThirtyFiveCharacters"
        self.assertEqual(sanitize("title", long_title), long_title)
        ov = validate(_sample(title=long_title), tax)
        self.assertFalse(ov["ok"])
        self.assertEqual(ov["errors"][0]["code"], "TITLE_OVERFLOW")
        self.assertIn("TITLE_OVERFLOW", detect_triggers(_sample(title=long_title), taxonomy=tax))

        existing = [{"parts": _sample()}]
        d2 = disambiguate(_sample(), existing)
        self.assertTrue(d2["changed"])
        self.assertEqual(d2["parts"]["title"], "DepositionOfWongPart2")
        existing.append({"parts": d2["parts"]})
        d3 = disambiguate(_sample(), existing)
        self.assertEqual(d3["parts"]["title"], "DepositionOfWongPart3")

        self.assertEqual(next_id_full([{"id": "FILE00000009"}], high_water=42), "FILE00000043")

    def test_js_python_row_hash_byte_exact_parity(self):
        row = {
            "id": "FILE00000001",
            "oldName": "raw-file.pdf",
            "newName": build_filename(_sample(), "pdf"),
            "parts": _sample(),
            "timestamp": 1734700000000,
            "prevHash": GENESIS,
            "chainVersion": 2,
        }
        py_digest = row_hash(GENESIS, row)

        node_script = r"""
const fs = require('node:fs');
const { webcrypto } = require('node:crypto');
const { TextEncoder, TextDecoder } = require('node:util');
const { JSDOM, VirtualConsole } = require('jsdom');
const { IDBFactory, IDBKeyRange } = require('fake-indexeddb');
const html = fs.readFileSync('v9/index.html', 'utf8');
const dom = new JSDOM(html, {
  url: 'http://localhost/v9/index.html',
  runScripts: 'dangerously',
  virtualConsole: new VirtualConsole(),
  beforeParse(w) {
    Object.defineProperty(w, 'crypto', { configurable: true, value: webcrypto });
    w.TextEncoder = TextEncoder; w.TextDecoder = TextDecoder;
    Object.defineProperty(w, 'indexedDB', { configurable: true, value: new IDBFactory() });
    w.IDBKeyRange = IDBKeyRange;
  }
});
const row = JSON.parse(process.argv[1]);
process.stdout.write(dom.window.IndexEngine.rowHash('0'.repeat(64), row));
dom.window.close();
"""
        proc = subprocess.run(
            ["node", "-e", node_script, json.dumps(row)],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(py_digest, proc.stdout.strip())


class TestLedgerRetentionAndAutomation(unittest.TestCase):
    def test_ledger_tamper_and_retention_hold_lock(self):
        with tempfile.TemporaryDirectory() as td:
            store = LedgerStore(Path(td) / "ledger.json")
            row = store.commit_record(_sample(), {"oldName": "scan.pdf", "extension": "pdf", "fileHash": "b" * 64})
            self.assertEqual(row["id"], "FILE00000001")
            self.assertTrue(store.verify_all()["ok"])

            # Retention INV-RET-01 HOLD_LOCK
            store.set_retention_state(row["id"], "UNDER_HOLD", "Litigation hold order #102")
            snapshot_ledger = json.dumps(store.ledger)
            with self.assertRaises(PolicyError) as ctx:
                store.set_retention_state(row["id"], "VOIDED", "Should be blocked")
            self.assertEqual(ctx.exception.code, "HOLD_LOCK")
            store.set_retention_state(row["id"], "REVIEW_FOR_RETENTION", "Hold released by counsel")
            store.set_retention_state(row["id"], "VOIDED", "Retention window elapsed")
            self.assertEqual(store.get_retention_map()[row["id"]], "VOIDED")
            self.assertEqual(json.dumps(store.ledger), snapshot_ledger)
            self.assertTrue(store.verify_all()["ok"])

            # Export CSV & JSONL
            csv_out = store.export_csv()
            self.assertTrue(csv_out.startswith("\ufeffArchive ID,"))
            jsonl_out = store.export_jsonl()
            self.assertEqual(len(jsonl_out.strip().splitlines()), 1)

            # Tamper detection without auto-repair
            store.ledger[0]["oldName"] = "tampered.pdf"
            self.assertFalse(store.verify_all()["ok"])
            self.assertFalse(store.verify_all()["ledger"]["ok"])

    def test_batch_rename_dry_run_execute_rollback_and_scripts(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            docs = base / "docs"
            docs.mkdir()
            good = docs / "2024-03-11 Smith v Wong Deposition Transcript FINAL.pdf"
            good.write_bytes(b"%PDF-1.4\n(Deposition Transcript)\n%%EOF")
            bad = docs / "undated_random_notes.txt"
            bad.write_text("no date anywhere here", encoding="utf-8")

            store = LedgerStore(base / "ledger.json")
            dry = batch_rename_directory(docs, store, dry_run=True, default_author="RWilliams")
            self.assertEqual(len(dry["planned"]), 1)
            self.assertEqual(len(dry["queued"]), 1)
            self.assertTrue(good.exists())
            self.assertEqual(len(store.ledger), 0)

            manifest_path = base / "rollback.json"
            executed = batch_rename_directory(
                docs, store, dry_run=False, default_author="RWilliams", rollback_manifest_path=manifest_path
            )
            self.assertEqual(len(executed["committed"]), 1)
            self.assertEqual(len(executed["queued"]), 1)
            self.assertFalse(good.exists())
            self.assertTrue((docs / executed["committed"][0]["newName"]).exists())
            self.assertTrue(bad.exists())  # Quarantined file never renamed blindly

            scripts = emit_rename_scripts(store.ledger, base / "scripts")
            self.assertIn("mv -n --", scripts["sh"].read_text(encoding="utf-8"))
            self.assertIn("SupportsShouldProcess=$true", scripts["ps1"].read_text(encoding="utf-8"))

            rb = rollback_from_manifest(manifest_path, verify_hash=True)
            self.assertEqual(len(rb["restored"]), 1)
            self.assertTrue(good.exists())

    def test_watcher_once_and_cloud_eml_intake(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            inbox = base / "inbox"
            archive = base / "archive"
            quarantine = base / "quarantine"
            inbox.mkdir()
            (inbox / "2025-05-01 Smith v Wong Hearing Transcript FINAL.pdf").write_bytes(b"transcript-bytes")
            (inbox / "missing_date_memo.txt").write_text("no date present", encoding="utf-8")

            store = LedgerStore(base / "ledger.json")
            res = watch_inbox(inbox, archive, store, quarantine_dir=quarantine, once=True, default_author="BKing")
            self.assertEqual(len(res["archived"]), 1)
            self.assertEqual(len(res["quarantined"]), 1)
            self.assertTrue(Path(res["archived"][0]["path"]).is_file())
            self.assertTrue(Path(res["quarantined"][0]["path"]).is_file())

            # Duplicate hash dropped back into inbox is skipped
            (inbox / "2025-05-01 Smith v Wong Hearing Transcript FINAL copy.pdf").write_bytes(b"transcript-bytes")
            res2 = watch_inbox(inbox, archive, store, quarantine_dir=quarantine, once=True, default_author="BKing")
            self.assertEqual(len(res2["duplicatesSkipped"]), 1)

            # .eml intake with MIME attachment
            msg = email.message.EmailMessage()
            msg["From"] = '"Dana Rivera" <dana@example.com>'
            msg["To"] = "counsel@example.com"
            msg["Date"] = "Tue, 12 Mar 2024 10:00:00 +0000"
            msg["Subject"] = "Smith v Wong Signed Lease Agreement FINAL"
            msg.set_content("Attached is the signed lease agreement for Smith v Wong.")
            msg.add_attachment(
                b"%PDF-1.4\nSigned Lease Content",
                maintype="application",
                subtype="pdf",
                filename="2024-03-12_Smith_v_Wong_Lease_FINAL.pdf",
            )
            eml_file = base / "2024-03-12_notice.eml"
            eml_file.write_bytes(msg.as_bytes())
            eml_res = ingest_eml(eml_file, store, extract_attachments_to=base / "att")
            self.assertEqual(len(eml_res["committed"]) + len(eml_res["queued"]), 2)
            # Ensure no raw bytes are persisted in ledger JSON
            raw_json = (base / "ledger.json").read_text(encoding="utf-8")
            self.assertNotIn("Signed Lease Content", raw_json)

            # Cloud folder intake
            cloud = base / "gdrive_sync"
            cloud.mkdir()
            (cloud / "2025-06-15 Harbor v Lane Signed Lease FINAL.pdf").write_bytes(b"lease-cloud-bytes")
            cloud_res = ingest_cloud_folder(cloud, store, provider="gdrive", default_author="BKing")
            self.assertEqual(cloud_res["sourceTag"], "CLOD.GDRV")
            self.assertEqual(len(cloud_res["committed"]), 1)

    def test_fts5_search_anomalies_package_and_scheduler(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            store = LedgerStore(base / "ledger.json")
            r1 = store.commit_record(
                _sample(priv="PUBL", priv2="SSN", type="TXRT", title="TaxReturn2024"),
                {"oldName": "tax.pdf", "extension": "pdf", "fileHash": "c" * 64},
            )
            r2 = store.commit_record(
                _sample(title="TaxReturn2024"),
                {"oldName": "tax2.pdf", "extension": "pdf", "fileHash": "c" * 64},
            )
            store.set_retention_state(r1["id"], "UNDER_HOLD", "Preservation hold")
            store.enqueue(
                "TITLE_OVERFLOW",
                _sample(title="A" * 40),
                {"chars": 40},
                {"fileName": "long.pdf"},
                at=int(time.time() * 1000) - 10 * 86_400_000,
            )

            idx = ArchiveSearchIndex(":memory:")
            idx.rebuild(store.ledger, store.get_retention_map())
            self.assertEqual(len(idx.search(text="TaxReturn2024")), 2)
            self.assertEqual(len(idx.search(retention="UNDER_HOLD")), 1)
            self.assertEqual(len(idx.search(hash_prefix="cccc")), 2)
            idx.close()

            an = analyze_policy_anomalies(store.ledger, store.queue, store.get_retention_map())
            self.assertGreaterEqual(an["counts"]["PRIVILEGE_UNDERSTATEMENT"], 1)
            self.assertEqual(an["counts"]["EXACT_HASH_DUPLICATE"], 1)
            self.assertEqual(an["counts"]["UNDER_HOLD_REVIEW"], 1)
            self.assertEqual(an["counts"]["STALE_SRQ"], 1)

            zip_path = base / "case-bundle.zip"
            pkg = build_case_package(store, zip_path, matter="SmithVWong", title="Test Hearing Packet")
            self.assertEqual(pkg["exhibitCount"], 2)
            with zipfile.ZipFile(zip_path, "r") as zf:
                self.assertIsNone(zf.testzip())
                names = set(zf.namelist())
                self.assertTrue({"MANIFEST.json", "CHRONOLOGY.csv", "HEARING_PACKET_INDEX.html", "collect-package.sh", "collect-package.ps1"} <= names)
                manifest = json.loads(zf.read("MANIFEST.json").decode("utf-8"))
                core = dict(manifest)
                sha = core.pop("manifestSha256")
                self.assertEqual(sha, sha256_utf8(stable_stringify(core)))

            audit_report = run_governance_audit(store, out_json_path=base / "audit.json")
            self.assertTrue(audit_report["chainsOk"])
            self.assertTrue((base / "audit.json").is_file())
            for kind in ("cron", "launchd", "systemd", "schtasks"):
                tpl = generate_schedule_template(kind, base, base / "ledger.json")
                self.assertIn("python_tools", tpl)

    def test_cli_selftest(self):
        res = run_selftest()
        self.assertTrue(res["ok"], res)
        self.assertEqual(cli_main(["selftest"]), 0)


if __name__ == "__main__":
    unittest.main()
