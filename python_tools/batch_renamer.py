"""Safe directory batch renamer with dry-run default, SRQ routing, rollback manifest, and cross-OS scripts."""

from __future__ import annotations

import datetime as _dt
import json
import os
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from .ai_namer import extract_snippet, local_extract
from .ledger import LedgerStore
from .policy import (
    SLOTS,
    PolicyError,
    build_filename,
    detect_triggers,
    disambiguate,
    next_id_full,
    normalize_extension,
    sha256_file,
    validate,
)


def bash_quote(value: str) -> str:
    return "'" + str(value).replace("'", "'\\''") + "'"


def batch_quote(value: str) -> str:
    return '"' + str(value).replace("%", "%%") + '"'


def ps_quote(value: str) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def emit_rename_scripts(rows: Sequence[Dict[str, Any]], out_dir: str | Path) -> Dict[str, Path]:
    """Writes ``rename.sh``, ``rename.ps1``, ``rename.bat``, and ``undo-rename.sh``."""
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    scriptable = [
        r for r in rows if r.get("oldName") and r.get("oldName") not in ("MANUAL_ENTRY", "QUEUED_ENTRY")
    ]

    sh_lines = [
        "#!/usr/bin/env bash",
        "# Index Engine v9.1.0.1 — forward rename",
        "# INV-SRQ-03: queued records are excluded by construction.",
        "set -euo pipefail",
        "",
    ]
    undo_lines = [
        "#!/usr/bin/env bash",
        "# Index Engine v9.1.0.1 — inverse rename (generated from the same ledger)",
        "set -euo pipefail",
        "",
    ]
    ps_lines = [
        "# Index Engine v9.1.0.1 — PowerShell forward rename (supports -WhatIf)",
        "[CmdletBinding(SupportsShouldProcess=$true)] param()",
        '$ErrorActionPreference = "Stop"',
        "",
    ]
    bat_lines = [
        "@echo off",
        "REM Index Engine v9.1.0.1 - forward rename",
        "setlocal DisableDelayedExpansion",
        "",
    ]
    for r in scriptable:
        old_n, new_n = str(r["oldName"]), str(r["newName"])
        sh_lines.append(f"mv -n -- {bash_quote(old_n)} {bash_quote(new_n)}")
        undo_lines.append(f"mv -n -- {bash_quote(new_n)} {bash_quote(old_n)}")
        ps_lines.append(f"if (Test-Path -LiteralPath {ps_quote(new_n)}) {{ throw 'Target already exists: ' + {ps_quote(new_n)} }}")
        ps_lines.append(f"if ($PSCmdlet.ShouldProcess({ps_quote(old_n)}, 'Rename to ' + {ps_quote(new_n)})) {{")
        ps_lines.append(f"  Rename-Item -LiteralPath {ps_quote(old_n)} -NewName {ps_quote(new_n)}")
        ps_lines.append("}")
        if not any(ch in old_n or ch in new_n for ch in ('"', "\r", "\n")):
            bat_lines.append(f"ren {batch_quote(old_n)} {batch_quote(new_n)}")

    paths = {
        "sh": target / "rename.sh",
        "ps1": target / "rename.ps1",
        "bat": target / "rename.bat",
        "undo": target / "undo-rename.sh",
    }
    paths["sh"].write_text("\n".join(sh_lines) + "\n", encoding="utf-8")
    paths["ps1"].write_text("\n".join(ps_lines) + "\n", encoding="utf-8")
    paths["bat"].write_text("\r\n".join(bat_lines) + "\r\n", encoding="utf-8")
    paths["undo"].write_text("\n".join(undo_lines) + "\n", encoding="utf-8")
    return paths


def batch_rename_directory(
    directory: str | Path,
    store: LedgerStore,
    *,
    dry_run: bool = True,
    intake_source: str = "USER.NA",
    intake_context: str = "",
    default_author: str = "Operator",
    default_case: str = "",
    rollback_manifest_path: Optional[str | Path] = None,
    min_confidence: float = 0.55,
) -> Dict[str, Any]:
    """Plans or executes V9.1.0.1 batch renames with SRQ quarantine and rollback support.

    Dry-run is enabled by default (``dry_run=True``). Flagged files (missing/ambiguous
    dates, ``TITLE > 35``, low confidence, or unknown codes) are NEVER renamed blindly:
    when ``dry_run=False`` they are recorded in the Smart Review Queue and left intact.
    """
    base = Path(directory)
    if not base.is_dir():
        raise FileNotFoundError(f"Directory not found: {base}")

    files = sorted(p for p in base.iterdir() if p.is_file() and not p.name.startswith("."))
    planned: List[Dict[str, Any]] = []
    committed: List[Dict[str, Any]] = []
    queued: List[Dict[str, Any]] = []
    rollback_ops: List[Dict[str, Any]] = []

    simulated_ledger = list(store.ledger)
    sim_hw = int(store.state.get("idHighWater", 0))

    for file_path in files:
        raw_bytes = file_path.read_bytes()
        digest = sha256_file(file_path)
        snip = extract_snippet(file_path.name, raw_bytes)
        ext_data = local_extract(
            file_path.name,
            file_size=len(raw_bytes),
            intake_source=intake_source,
            intake_context=intake_context,
            snippet=snip["snippet"],
            email_headers=snip["emailHeaders"],
            default_author=default_author,
            default_case=default_case,
        )
        parts = {k: ext_data.get(k, "") for k in SLOTS if k != "id"}
        parts["ambiguous"] = ext_data.get("ambiguous", False)
        triggers = detect_triggers(parts, {"confidence": ext_data["confidence"]}, store.taxonomy)
        if ext_data["confidence"] < min_confidence and "LOW_CONFIDENCE" not in triggers:
            triggers.append("LOW_CONFIDENCE")

        clean_parts = {k: parts[k] for k in SLOTS if k != "id"}
        check = validate(clean_parts, store.taxonomy)
        if triggers or not check["ok"]:
            primary = triggers[0] if triggers else check["errors"][0]["code"]
            if not dry_run:
                item = store.enqueue(
                    primary,
                    clean_parts,
                    {"triggers": triggers, "confidence": ext_data["confidence"]},
                    {"fileName": file_path.name, "extension": ext_data["extension"], "fileHash": digest},
                )
                queued.append({"file": file_path.name, "trigger": primary, "queueId": item["queueId"]})
            else:
                queued.append({"file": file_path.name, "trigger": primary, "queueId": "DRY-RUN"})
            continue

        if dry_run:
            dis = disambiguate(clean_parts, simulated_ledger)
            if dis.get("titleOverflow"):
                queued.append({"file": file_path.name, "trigger": "DISAMBIGUATION_OVERFLOW", "queueId": "DRY-RUN"})
                continue
            next_fid = next_id_full(simulated_ledger, sim_hw)
            sim_hw = max(sim_hw, int(next_fid[4:]))
            final_parts = dict(dis["parts"])
            final_parts["id"] = next_fid
            new_name = build_filename(final_parts, normalize_extension(ext_data["extension"]))
            simulated_ledger.append({"id": next_fid, "parts": final_parts, "newName": new_name})
            planned.append({"oldName": file_path.name, "newName": new_name, "id": next_fid, "sha256": digest})
        else:
            row = store.commit_record(
                clean_parts,
                {
                    "oldName": file_path.name,
                    "extension": ext_data["extension"],
                    "fileHash": digest,
                    "fileSize": len(raw_bytes),
                    "mimeType": ext_data["mimeType"],
                    "sourceFamily": ext_data["sourceFamily"],
                    "sourceSpecific": ext_data["sourceSpecific"],
                    "provenance": "python-batch-renamer",
                },
            )
            dest = base / row["newName"]
            if dest.exists():
                raise PolicyError("TARGET_EXISTS", f"Refusing to overwrite existing file: {dest}")
            os.replace(file_path, dest)
            committed.append({"oldName": file_path.name, "newName": row["newName"], "id": row["id"], "sha256": digest})
            rollback_ops.append(
                {
                    "id": row["id"],
                    "oldPath": str(file_path),
                    "newPath": str(dest),
                    "sha256": digest,
                }
            )

    manifest_written: Optional[str] = None
    if not dry_run and rollback_manifest_path is not None:
        mpath = Path(rollback_manifest_path)
        mpath.parent.mkdir(parents=True, exist_ok=True)
        manifest = {
            "schemaVersion": "9.1.0.1",
            "createdAt": _dt.datetime.now(_dt.timezone.utc).isoformat(),
            "directory": str(base),
            "operations": rollback_ops,
        }
        mpath.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        manifest_written = str(mpath)

    return {
        "dryRun": dry_run,
        "planned": planned,
        "committed": committed,
        "queued": queued,
        "rollbackManifest": manifest_written,
    }


def rollback_from_manifest(manifest_path: str | Path, *, verify_hash: bool = True) -> Dict[str, Any]:
    """Restores original filenames in reverse order after verifying each file's SHA-256."""
    mpath = Path(manifest_path)
    manifest = json.loads(mpath.read_text(encoding="utf-8"))
    restored: List[Dict[str, str]] = []
    skipped: List[Dict[str, str]] = []
    for op in reversed(manifest.get("operations", [])):
        new_p = Path(op["newPath"])
        old_p = Path(op["oldPath"])
        if not new_p.exists():
            skipped.append({"path": str(new_p), "reason": "missing"})
            continue
        if old_p.exists():
            skipped.append({"path": str(old_p), "reason": "destination_exists"})
            continue
        if verify_hash and op.get("sha256"):
            actual = sha256_file(new_p)
            if actual != op["sha256"]:
                raise PolicyError(
                    "INTEGRITY_FAILED",
                    f"SHA-256 mismatch during rollback for {new_p.name}: expected {op['sha256']}, got {actual}",
                )
        shutil.move(str(new_p), str(old_p))
        restored.append({"from": str(new_p), "to": str(old_p), "id": op.get("id", "")})
    return {"restored": restored, "skipped": skipped}
