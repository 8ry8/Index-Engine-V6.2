"""Deterministic Case Package & Hearing Packet ZIP builder matching the V9.1.0.1 SPA."""

from __future__ import annotations

import csv
import datetime as _dt
import html
import io
import json
import re
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from .batch_renamer import bash_quote, ps_quote
from .ledger import LedgerStore
from .policy import GENESIS, sha256_utf8, stable_stringify

_CSV_FORMULA_RE = re.compile(r"^[=+\-@\t\r]")


def _csv_safe(value: Any) -> str:
    s = "" if value is None else str(value)
    return ("'" + s) if _CSV_FORMULA_RE.match(s) else s


def build_case_package(
    store: LedgerStore,
    out_zip_path: str | Path,
    *,
    matter: Optional[str] = None,
    exhibit_ids: Optional[Sequence[str]] = None,
    title: str = "Evidentiary Chronology & Exhibit Packet",
    forum: str = "",
    preparer: str = "local-operator",
    notes: str = "",
    source_dir: Optional[str | Path] = None,
    generated_at: Optional[str] = None,
) -> Dict[str, Any]:
    """Builds a deterministic ZIP case package with MANIFEST.json, CSV chronology, HTML packet, and collectors."""
    ret_map = store.get_retention_map()
    by_id = {row["id"]: row for row in store.ledger}

    if exhibit_ids is not None:
        selected = [by_id[fid] for fid in exhibit_ids if fid in by_id]
    elif matter:
        m_low = matter.strip().lower()
        selected = [r for r in store.ledger if str((r.get("parts") or {}).get("cs", "")).lower() == m_low]
    else:
        selected = list(store.ledger)

    selected.sort(key=lambda r: (str((r.get("parts") or {}).get("date", "")), str(r.get("id", ""))))

    exhibits: List[Dict[str, Any]] = []
    for idx, r in enumerate(selected, start=1):
        p = r.get("parts") or {}
        exhibits.append(
            {
                "exhibit": f"EXH-{idx:03d}",
                "id": r["id"],
                "date": p.get("date", ""),
                "cs": p.get("cs", ""),
                "type": p.get("type", ""),
                "type2": p.get("type2", "NA"),
                "title": p.get("title", ""),
                "ver": p.get("ver", ""),
                "priv": p.get("priv", ""),
                "priv2": p.get("priv2", "NA"),
                "origin": p.get("origin", ""),
                "origin2": p.get("origin2", "NA"),
                "author": p.get("author", ""),
                "canonicalName": r["newName"],
                "originalName": r.get("oldName", ""),
                "sha256": r.get("fileHash", ""),
                "chainHash": r.get("hash", ""),
                "retentionState": ret_map.get(r["id"], "ACTIVE"),
            }
        )

    manifest_core = {
        "schemaVersion": "9.1.0.1",
        "packageType": "EFNAI-CASE-PACKAGE",
        "title": title,
        "matter": matter or "ALL",
        "forum": forum,
        "preparer": preparer,
        "notes": notes,
        "generatedAt": generated_at or _dt.datetime.now(_dt.timezone.utc).isoformat(),
        "ledgerChainHead": store.ledger[-1]["hash"] if store.ledger else GENESIS,
        "exhibitCount": len(exhibits),
        "exhibits": exhibits,
    }
    manifest_sha = sha256_utf8(stable_stringify(manifest_core))
    manifest = dict(manifest_core, manifestSha256=manifest_sha)

    csv_buf = io.StringIO()
    writer = csv.writer(csv_buf, lineterminator="\n")
    writer.writerow(
        [
            "Exhibit", "Date", "Case", "TYPE", "TYPE2", "PRIV", "PRIV2",
            "Canonical Filename", "Archive ID", "Intake SHA-256", "Retention State",
        ]
    )
    for row in exhibits:
        writer.writerow(
            [
                _csv_safe(row["exhibit"]),
                _csv_safe(row["date"]),
                _csv_safe(row["cs"]),
                _csv_safe(row["type"]),
                _csv_safe(row["type2"]),
                _csv_safe(row["priv"]),
                _csv_safe(row["priv2"]),
                _csv_safe(row["canonicalName"]),
                _csv_safe(row["id"]),
                _csv_safe(row["sha256"]),
                _csv_safe(row["retentionState"]),
            ]
        )
    chronology_csv = "\ufeff" + csv_buf.getvalue()

    table_rows = "\n".join(
        "<tr>"
        f"<td class='mono'><strong>{html.escape(row['exhibit'])}</strong></td>"
        f"<td class='mono'>{html.escape(row['date'])}</td>"
        f"<td class='mono'>{html.escape(row['canonicalName'])}</td>"
        f"<td class='mono'>{html.escape(row['priv'] + '.' + row['priv2'])}</td>"
        f"<td class='mono'>{html.escape(row['retentionState'])}</td>"
        f"<td class='mono'>{html.escape((row['sha256'][:16] + '…') if row['sha256'] else '—')}</td>"
        "</tr>"
        for row in exhibits
    )
    packet_html = (
        "<!DOCTYPE html><html lang='en'><head><meta charset='UTF-8'>"
        f"<title>{html.escape(title)}</title>"
        "<style>body{font-family:system-ui,-apple-system,sans-serif;color:#0f172a;margin:2rem;line-height:1.45}"
        "table{width:100%;border-collapse:collapse;margin-top:1rem;font-size:12px}"
        "th,td{border:1px solid #cbd5e1;padding:6px 8px;text-align:left;vertical-align:top}"
        "th{background:#f1f5f9}.mono{font-family:ui-monospace,monospace;font-size:11px;word-break:break-all}</style>"
        f"</head><body><h1>{html.escape(title)}</h1>"
        f"<p><strong>Matter:</strong> {html.escape(manifest['matter'])} · "
        f"<strong>Forum:</strong> {html.escape(forum or '—')} · "
        f"<strong>Preparer:</strong> {html.escape(preparer)}</p>"
        f"<p class='mono'><strong>Manifest SHA-256:</strong> {html.escape(manifest_sha)}<br>"
        f"<strong>Ledger Chain Tip:</strong> {html.escape(manifest['ledgerChainHead'])}</p>"
        + (f"<p><strong>Notes:</strong> {html.escape(notes)}</p>" if notes else "")
        + "<table><thead><tr><th>Exhibit</th><th>Date</th><th>Canonical Filename (V9.1.0.1)</th>"
        f"<th>PRIV</th><th>Retention</th><th>SHA-256</th></tr></thead><tbody>{table_rows}</tbody></table></body></html>\n"
    )

    collect_sh = (
        "#!/usr/bin/env bash\n# EFNAI V9.1.0.1 Case Package Collector\n"
        'set -euo pipefail\nSRC_DIR="${1:-.}"\nOUT_DIR="./exhibits"\nmkdir -p "$OUT_DIR"\n'
        + "\n".join(
            f'cp -n -- "$SRC_DIR/"{bash_quote(row["canonicalName"])} "$OUT_DIR/"{bash_quote(row["exhibit"] + "__" + row["canonicalName"])}'
            for row in exhibits
        )
        + "\n"
    )
    collect_ps1 = (
        "# EFNAI V9.1.0.1 Case Package Collector (PowerShell)\n"
        'param([string]$SourceDir = ".", [string]$OutDir = ".\\exhibits")\n'
        "New-Item -ItemType Directory -Force -Path $OutDir | Out-Null\n"
        + "\n".join(
            f"Copy-Item -LiteralPath (Join-Path $SourceDir {ps_quote(row['canonicalName'])}) "
            f"-Destination (Join-Path $OutDir {ps_quote(row['exhibit'] + '__' + row['canonicalName'])}) -ErrorAction Stop"
            for row in exhibits
        )
        + "\n"
    )

    out_path = Path(out_zip_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fixed_dt = (1980, 1, 1, 0, 0, 0)
    copied_exhibits = 0

    def _write_entry(zf: zipfile.ZipFile, name: str, data: bytes) -> None:
        zi = zipfile.ZipInfo(name, date_time=fixed_dt)
        zi.compress_type = zipfile.ZIP_DEFLATED
        zf.writestr(zi, data)

    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        _write_entry(zf, "MANIFEST.json", (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        _write_entry(zf, "CHRONOLOGY.csv", chronology_csv.encode("utf-8"))
        _write_entry(zf, "HEARING_PACKET_INDEX.html", packet_html.encode("utf-8"))
        _write_entry(zf, "collect-package.sh", collect_sh.encode("utf-8"))
        _write_entry(zf, "collect-package.ps1", collect_ps1.encode("utf-8"))
        if source_dir is not None:
            src_base = Path(source_dir)
            for row in exhibits:
                candidate = src_base / row["canonicalName"]
                if candidate.is_file():
                    _write_entry(
                        zf,
                        f"exhibits/{row['exhibit']}__{row['canonicalName']}",
                        candidate.read_bytes(),
                    )
                    copied_exhibits += 1

    return {
        "zipPath": str(out_path),
        "manifest": manifest,
        "manifestSha256": manifest_sha,
        "exhibitCount": len(exhibits),
        "embeddedFiles": copied_exhibits,
    }
