"""SQLite FTS5 archive search index and 7-category V9.1.0.1 governance anomaly analyzer."""

from __future__ import annotations

import re
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from .policy import (
    SENSITIVE_PRIV2,
    SENSITIVE_TYPES,
    load_default_taxonomy,
)

ANOMALY_CATEGORIES = (
    "EXACT_HASH_DUPLICATE",
    "STEM_COLLISION_SERIES",
    "PRIVILEGE_UNDERSTATEMENT",
    "CUSTOM_TAXONOMY_DRIFT",
    "MISSING_INTAKE_HASH",
    "UNDER_HOLD_REVIEW",
    "STALE_SRQ",
)


class ArchiveSearchIndex:
    """Faceted + full-text SQLite FTS5 search index over EFNAI V9.1.0.1 ledgers."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self.db_path = str(db_path)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        cur = self.conn.cursor()
        cur.executescript(
            """
            CREATE TABLE IF NOT EXISTS records (
                id TEXT PRIMARY KEY,
                date TEXT,
                cs TEXT,
                type TEXT,
                type2 TEXT,
                title TEXT,
                ver TEXT,
                priv TEXT,
                priv2 TEXT,
                origin TEXT,
                origin2 TEXT,
                author TEXT,
                new_name TEXT,
                old_name TEXT,
                file_hash TEXT,
                chain_hash TEXT,
                provenance TEXT,
                retention TEXT,
                snippet TEXT
            );
            CREATE VIRTUAL TABLE IF NOT EXISTS records_fts USING fts5(
                id UNINDEXED,
                cs,
                title,
                new_name,
                old_name,
                author,
                provenance,
                snippet
            );
            """
        )
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def rebuild(
        self,
        ledger: Sequence[Dict[str, Any]],
        retention_map: Optional[Dict[str, str]] = None,
        snippets_map: Optional[Dict[str, str]] = None,
    ) -> int:
        ret_map = retention_map or {}
        snip_map = snippets_map or {}
        cur = self.conn.cursor()
        cur.execute("DELETE FROM records")
        cur.execute("DELETE FROM records_fts")
        count = 0
        for row in ledger or []:
            p = row.get("parts") or {}
            fid = str(row.get("id") or "")
            fhash = str(row.get("fileHash") or "")
            snippet = snip_map.get(fhash, "") if fhash else ""
            ret = ret_map.get(fid, "ACTIVE")
            cur.execute(
                """
                INSERT OR REPLACE INTO records
                (id, date, cs, type, type2, title, ver, priv, priv2, origin, origin2,
                 author, new_name, old_name, file_hash, chain_hash, provenance, retention, snippet)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    fid,
                    str(p.get("date") or ""),
                    str(p.get("cs") or ""),
                    str(p.get("type") or ""),
                    str(p.get("type2") or "NA"),
                    str(p.get("title") or ""),
                    str(p.get("ver") or ""),
                    str(p.get("priv") or ""),
                    str(p.get("priv2") or "NA"),
                    str(p.get("origin") or ""),
                    str(p.get("origin2") or "NA"),
                    str(p.get("author") or ""),
                    str(row.get("newName") or ""),
                    str(row.get("oldName") or ""),
                    fhash,
                    str(row.get("hash") or ""),
                    str(row.get("provenance") or ""),
                    ret,
                    snippet,
                ),
            )
            cur.execute(
                """
                INSERT INTO records_fts (id, cs, title, new_name, old_name, author, provenance, snippet)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    fid,
                    str(p.get("cs") or ""),
                    str(p.get("title") or ""),
                    str(row.get("newName") or ""),
                    str(row.get("oldName") or ""),
                    str(p.get("author") or ""),
                    str(row.get("provenance") or ""),
                    snippet,
                ),
            )
            count += 1
        self.conn.commit()
        return count

    def search(
        self,
        *,
        text: str = "",
        cs: str = "",
        type: str = "",
        type2: str = "",
        priv: str = "",
        priv2: str = "",
        origin: str = "",
        origin2: str = "",
        author: str = "",
        retention: str = "",
        date_from: str = "",
        date_to: str = "",
        hash_prefix: str = "",
    ) -> List[Dict[str, Any]]:
        clauses: List[str] = []
        params: List[Any] = []

        if text.strip():
            tokens = [re.sub(r'[^A-Za-z0-9_]', '', t) for t in text.strip().split() if t]
            tokens = [t for t in tokens if t]
            if tokens:
                fts_expr = " AND ".join(f'"{t}"*' for t in tokens)
                clauses.append(
                    "(r.id IN (SELECT id FROM records_fts WHERE records_fts MATCH ?) "
                    "OR lower(r.new_name) LIKE ? OR lower(r.snippet) LIKE ?)"
                )
                like_val = f"%{text.strip().lower()}%"
                params.extend([fts_expr, like_val, like_val])
            else:
                like_val = f"%{text.strip().lower()}%"
                clauses.append("(lower(r.new_name) LIKE ? OR lower(r.snippet) LIKE ?)")
                params.extend([like_val, like_val])

        for col, val in (
            ("type", type),
            ("type2", type2),
            ("priv", priv),
            ("priv2", priv2),
            ("origin", origin),
            ("origin2", origin2),
            ("retention", retention),
        ):
            if val:
                clauses.append(f"r.{col} = ?")
                params.append(val)

        if cs:
            clauses.append("lower(r.cs) LIKE ?")
            params.append(f"%{cs.strip().lower()}%")
        if author:
            clauses.append("lower(r.author) LIKE ?")
            params.append(f"%{author.strip().lower()}%")
        if date_from:
            clauses.append("r.date >= ?")
            params.append(date_from.replace("-", "."))
        if date_to:
            clauses.append("r.date <= ?")
            params.append(date_to.replace("-", "."))
        if hash_prefix:
            pref = f"{hash_prefix.strip().lower()}%"
            clauses.append("(lower(r.file_hash) LIKE ? OR lower(r.chain_hash) LIKE ?)")
            params.extend([pref, pref])

        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        sql = f"SELECT r.* FROM records r {where} ORDER BY r.date ASC, r.id ASC"
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]


def analyze_policy_anomalies(
    ledger: Sequence[Dict[str, Any]],
    queue: Sequence[Dict[str, Any]] = (),
    retention_map: Optional[Dict[str, str]] = None,
    *,
    now_ms: Optional[int] = None,
) -> Dict[str, Any]:
    """Runs all 7 governance anomaly checks mirroring ``analyzePolicyAnomalies`` in the SPA."""
    ret_map = retention_map or {}
    master = load_default_taxonomy()
    master_sets = {cat: set(codes.keys()) for cat, codes in master.items()}

    findings: List[Dict[str, Any]] = []
    by_hash: Dict[str, List[Dict[str, Any]]] = {}
    by_base: Dict[str, List[Dict[str, Any]]] = {}

    for r in ledger or []:
        p = r.get("parts") or {}
        fid = str(r.get("id") or "")
        state = ret_map.get(fid, "ACTIVE")
        fhash = str(r.get("fileHash") or "")
        if state != "VOIDED" and fhash:
            by_hash.setdefault(fhash, []).append(r)

        base_title = re.sub(r"Part\d+$", "", str(p.get("title") or ""))
        stem_key = "|".join([str(p.get("date") or ""), str(p.get("cs") or ""), str(p.get("type") or ""), base_title]).upper()
        by_base.setdefault(stem_key, []).append(r)

        if p.get("priv") == "PUBL" and (p.get("priv2") in SENSITIVE_PRIV2 or p.get("type") in SENSITIVE_TYPES):
            trigger_desc = f"PRIV2={p.get('priv2')}" if p.get("priv2") in SENSITIVE_PRIV2 else f"TYPE={p.get('type')}"
            findings.append(
                {
                    "category": "PRIVILEGE_UNDERSTATEMENT",
                    "severity": "high",
                    "id": fid,
                    "name": r.get("newName", ""),
                    "detail": f"PRIV=PUBL paired with sensitive {trigger_desc}.",
                }
            )

        custom_used: List[str] = []
        for slot, cat in (
            ("type", "types"),
            ("type2", "types2"),
            ("priv", "privs"),
            ("priv2", "privs2"),
            ("origin", "origins"),
            ("origin2", "origins2"),
        ):
            val = p.get(slot)
            if val and val not in master_sets[cat]:
                custom_used.append(f"{slot.upper()}={val}")
        if custom_used:
            findings.append(
                {
                    "category": "CUSTOM_TAXONOMY_DRIFT",
                    "severity": "medium",
                    "id": fid,
                    "name": r.get("newName", ""),
                    "detail": "Uses custom non-master code(s): " + ", ".join(custom_used) + ".",
                }
            )

        if not fhash:
            findings.append(
                {
                    "category": "MISSING_INTAKE_HASH",
                    "severity": "low",
                    "id": fid,
                    "name": r.get("newName", ""),
                    "detail": "Committed without source file SHA-256 intake digest (manual entry or migrated row).",
                }
            )

        if state == "UNDER_HOLD":
            findings.append(
                {
                    "category": "UNDER_HOLD_REVIEW",
                    "severity": "info",
                    "id": fid,
                    "name": r.get("newName", ""),
                    "detail": "Active Legal Hold (UNDER_HOLD) — voiding is blocked by INV-RET-01.",
                }
            )

    for fhash, rows in by_hash.items():
        if len(rows) > 1:
            findings.append(
                {
                    "category": "EXACT_HASH_DUPLICATE",
                    "severity": "high",
                    "id": ", ".join(str(x.get("id", "")) for x in rows),
                    "name": rows[0].get("newName", ""),
                    "detail": f"{len(rows)} active records share exact intake SHA-256 {fhash[:16]}….",
                }
            )

    for stem_key, rows in by_base.items():
        if len(rows) > 1 or any(bool(x.get("disambiguated")) for x in rows):
            findings.append(
                {
                    "category": "STEM_COLLISION_SERIES",
                    "severity": "medium",
                    "id": ", ".join(str(x.get("id", "")) for x in rows),
                    "name": rows[0].get("newName", ""),
                    "detail": f"{len(rows)} records share DATE/CASE/TYPE/base-TITLE series (including Part2/Part3 suffixes).",
                }
            )

    cutoff = (int(time.time() * 1000) if now_ms is None else now_ms) - 7 * 24 * 60 * 60 * 1000
    for q in queue or []:
        created = q.get("createdAt")
        if isinstance(created, (int, float)) and created < cutoff:
            findings.append(
                {
                    "category": "STALE_SRQ",
                    "severity": "medium",
                    "id": str(q.get("queueId") or ""),
                    "name": (q.get("meta") or {}).get("fileName") or str(q.get("queueId") or ""),
                    "detail": f"Smart Review Queue item pending more than 7 days ({q.get('trigger')}).",
                }
            )

    counts = {cat: 0 for cat in ANOMALY_CATEGORIES}
    for f in findings:
        counts[f["category"]] = counts.get(f["category"], 0) + 1
    return {"findings": findings, "counts": counts, "total": len(findings)}
