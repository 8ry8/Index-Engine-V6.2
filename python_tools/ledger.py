"""Atomic JSON LedgerStore with V2 hash-chained ledger, audit, and retention logs."""

from __future__ import annotations

import copy
import csv
import io
import json
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from .policy import (
    GENESIS,
    MAX_FILENAME_LEN,
    RETENTION_STATES,
    SLOTS,
    PolicyError,
    build_filename,
    disambiguate,
    legacy_row_hash,
    load_default_taxonomy,
    load_v8_legal_pack,
    next_id_full,
    normalize_extension,
    parse_name,
    row_hash,
    validate,
)

_CSV_FORMULA_RE = re.compile(r"^[=+\-@\t\r]")


def _now_ms() -> int:
    return int(time.time() * 1000)


def verify_chain(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    prev = GENESIS
    broken: List[Dict[str, Any]] = []
    for i, row in enumerate(rows or []):
        if row.get("chainVersion") == 2:
            expected = row_hash(prev, row)
        else:
            expected = legacy_row_hash(prev, row.get("id", ""), row.get("newName", ""), row.get("timestamp", ""))
        if row.get("prevHash") != prev or row.get("hash") != expected:
            broken.append(
                {"index": i, "id": row.get("id"), "expected": expected, "actual": row.get("hash")}
            )
        prev = str(row.get("hash") or "")
    return {"ok": len(broken) == 0, "broken": broken, "head": prev}


def verify_audit_chain(log: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    return verify_chain(log)


def verify_retention_chain(log: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    return verify_chain(log)


def get_retention_map(log: Sequence[Dict[str, Any]]) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for ev in log or []:
        fid = ev.get("fileId")
        st = ev.get("state")
        if fid and st in RETENTION_STATES:
            out[str(fid)] = str(st)
    return out


def make_audit_entry(
    log: Sequence[Dict[str, Any]],
    op: str,
    detail: Optional[Dict[str, Any]] = None,
    at: Optional[int] = None,
) -> List[Dict[str, Any]]:
    entries = list(log or [])
    prev = entries[-1]["hash"] if entries else GENESIS
    row: Dict[str, Any] = {
        "op": op,
        "detail": detail or {},
        "at": _now_ms() if at is None else at,
        "prevHash": prev,
        "chainVersion": 2,
    }
    row["hash"] = row_hash(prev, row)
    entries.append(row)
    return entries


def make_retention_entry(
    log: Sequence[Dict[str, Any]],
    file_id: str,
    canonical_name: str,
    prev_state: str,
    next_state: str,
    reason: str,
    operator: str = "local-operator",
    at: Optional[int] = None,
) -> List[Dict[str, Any]]:
    if next_state not in RETENTION_STATES:
        raise PolicyError("RETENTION_INVALID", f"Unsupported retention state: {next_state}")
    if prev_state == "UNDER_HOLD" and next_state == "VOIDED":
        raise PolicyError(
            "HOLD_LOCK",
            f"INV-RET-01: Record {file_id} is UNDER_HOLD and cannot transition to VOIDED until the legal hold is explicitly released.",
        )
    cleaned_reason = str(reason or "").strip()
    if not cleaned_reason:
        raise PolicyError("RETENTION_REASON", "A governance justification is required for retention transitions.")
    entries = list(log or [])
    prev_hash = entries[-1]["hash"] if entries else GENESIS
    row: Dict[str, Any] = {
        "id": f"RET-{len(entries) + 1:06d}",
        "fileId": file_id,
        "canonicalName": canonical_name or "",
        "fromState": prev_state or "ACTIVE",
        "state": next_state,
        "reason": cleaned_reason,
        "operator": operator or "local-operator",
        "at": _now_ms() if at is None else at,
        "prevHash": prev_hash,
        "chainVersion": 2,
    }
    row["hash"] = row_hash(prev_hash, row)
    entries.append(row)
    return entries


def _csv_safe(value: Any) -> str:
    text = "" if value is None else str(value)
    if _CSV_FORMULA_RE.match(text):
        text = "'" + text
    return text


class LedgerStore:
    """Atomic, file-backed JSON archive state matching the V9.1.0.1 SPA schema."""

    def __init__(self, path: str | Path, taxonomy_dir: Optional[Path] = None) -> None:
        self.path = Path(path)
        self.taxonomy_dir = taxonomy_dir
        self.state = self._load_or_init()

    def _default_state(self) -> Dict[str, Any]:
        return {
            "schemaVersion": "9.1.0.1",
            "ledger": [],
            "queue": [],
            "audit": [],
            "retention": [],
            "idHighWater": 0,
            "srqSeq": 0,
            "taxonomy": load_default_taxonomy(self.taxonomy_dir),
        }

    def _load_or_init(self) -> Dict[str, Any]:
        if self.path.exists():
            data = json.loads(self.path.read_text(encoding="utf-8"))
            base = self._default_state()
            base.update(data)
            if not base.get("taxonomy"):
                base["taxonomy"] = load_default_taxonomy(self.taxonomy_dir)
            return base
        return self._default_state()

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.state, ensure_ascii=False, indent=2) + "\n"
        fd, tmp_name = tempfile.mkstemp(prefix=".efnai-", suffix=".tmp", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_name, self.path)
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise

    @property
    def ledger(self) -> List[Dict[str, Any]]:
        return self.state["ledger"]

    @property
    def queue(self) -> List[Dict[str, Any]]:
        return self.state["queue"]

    @property
    def audit(self) -> List[Dict[str, Any]]:
        return self.state["audit"]

    @property
    def retention(self) -> List[Dict[str, Any]]:
        return self.state["retention"]

    @property
    def taxonomy(self) -> Dict[str, Dict[str, str]]:
        return self.state["taxonomy"]

    def load_v8_legal_extension_pack(self) -> int:
        if not verify_audit_chain(self.audit)["ok"]:
            raise PolicyError("AUDIT_CHAIN_BROKEN", "Audit chain is invalid; refusing write.")
        merged, added = load_v8_legal_pack(self.taxonomy, self.taxonomy_dir)
        self.state["taxonomy"] = merged
        self.state["audit"] = make_audit_entry(
            self.audit, "TAXONOMY_PACK_LOAD", {"pack": "v8-litigation-discovery", "added": added}
        )
        self.save()
        return added

    def verify_all(self) -> Dict[str, Any]:
        l_res = verify_chain(self.ledger)
        a_res = verify_audit_chain(self.audit)
        r_res = verify_retention_chain(self.retention)
        return {
            "ok": l_res["ok"] and a_res["ok"] and r_res["ok"],
            "ledger": l_res,
            "audit": a_res,
            "retention": r_res,
        }

    def get_retention_map(self) -> Dict[str, str]:
        return get_retention_map(self.retention)

    def commit_record(
        self,
        parts: Dict[str, Any],
        metadata: Optional[Dict[str, Any]] = None,
        *,
        at: Optional[int] = None,
    ) -> Dict[str, Any]:
        meta = dict(metadata or {})
        if not verify_chain(self.ledger)["ok"]:
            raise PolicyError("CHAIN_BROKEN", "Ledger hash chain is broken; refusing append.")
        if not verify_audit_chain(self.audit)["ok"]:
            raise PolicyError("AUDIT_CHAIN_BROKEN", "Audit hash chain is broken; refusing append.")

        clean_parts = {k: parts.get(k, "") for k in SLOTS if k != "id"}
        check = validate(clean_parts, self.taxonomy)
        if not check["ok"]:
            first = check["errors"][0]
            raise PolicyError(first["code"], first["msg"])

        dis = disambiguate(clean_parts, self.ledger)
        if dis.get("titleOverflow"):
            raise PolicyError(
                "DISAMBIGUATION_OVERFLOW",
                f"Duplicate suffix Part{dis['ordinal']} exceeds the 35-character TITLE limit.",
            )

        ext = normalize_extension(meta.get("extension", ""))
        assigned_id = next_id_full(self.ledger, self.state["idHighWater"])
        final_parts = dict(dis["parts"])
        final_parts["id"] = assigned_id
        new_name = build_filename(final_parts, ext)
        if len(new_name) > MAX_FILENAME_LEN:
            raise PolicyError(
                "FILENAME_OVERFLOW",
                f"Canonical filename length {len(new_name)} exceeds {MAX_FILENAME_LEN}-character budget.",
            )

        ts = _now_ms() if at is None else at
        prev_hash = self.ledger[-1]["hash"] if self.ledger else GENESIS
        row: Dict[str, Any] = {
            "id": assigned_id,
            "oldName": str(meta.get("oldName") or "MANUAL_ENTRY"),
            "newName": new_name,
            "extension": ext,
            "parts": final_parts,
            "fileHash": str(meta.get("fileHash") or ""),
            "fileSize": int(meta.get("fileSize") or 0),
            "mimeType": str(meta.get("mimeType") or ""),
            "sourceFamily": str(meta.get("sourceFamily") or final_parts["origin"]),
            "sourceSpecific": str(meta.get("sourceSpecific") or final_parts["origin2"]),
            "provenance": str(meta.get("provenance") or "cli"),
            "disambiguated": bool(dis["changed"]),
            "timestamp": ts,
            "prevHash": prev_hash,
            "chainVersion": 2,
        }
        row["hash"] = row_hash(prev_hash, row)

        id_num = int(assigned_id[4:])
        self.state["ledger"].append(row)
        self.state["idHighWater"] = max(int(self.state["idHighWater"]), id_num)
        self.state["audit"] = make_audit_entry(
            self.audit,
            "COMMIT",
            {"id": assigned_id, "newName": new_name, "disambiguated": bool(dis["changed"])},
            at=ts,
        )
        self.save()
        return row

    def enqueue(
        self,
        trigger: str,
        parts: Dict[str, Any],
        detected: Optional[Dict[str, Any]] = None,
        meta: Optional[Dict[str, Any]] = None,
        *,
        at: Optional[int] = None,
    ) -> Dict[str, Any]:
        if not verify_audit_chain(self.audit)["ok"]:
            raise PolicyError("AUDIT_CHAIN_BROKEN", "Audit hash chain is broken; refusing queue append.")
        seq = int(self.state.get("srqSeq", 0))
        for existing in self.queue:
            m = re.match(r"^SRQ-(\d+)$", str(existing.get("queueId") or ""))
            if m:
                seq = max(seq, int(m.group(1)))
        seq += 1
        ts = _now_ms() if at is None else at
        item = {
            "queueId": f"SRQ-{seq:06d}",
            "trigger": trigger,
            "severity": "blocking",
            "parts": copy.deepcopy(parts),
            "detected": copy.deepcopy(detected or {}),
            "meta": copy.deepcopy(meta or {}),
            "createdAt": ts,
            "status": "REVIEW",
            "resolvedBy": None,
            "resolvedAt": None,
        }
        self.state["srqSeq"] = seq
        self.state["queue"].append(item)
        self.state["audit"] = make_audit_entry(
            self.audit,
            "QUARANTINE",
            {"queueId": item["queueId"], "trigger": trigger, "fileName": (meta or {}).get("fileName", "")},
            at=ts,
        )
        self.save()
        return item

    def resolve_queue(
        self,
        queue_id: str,
        corrected_parts: Dict[str, Any],
        operator: str = "local-operator",
        *,
        at: Optional[int] = None,
    ) -> Dict[str, Any]:
        idx = next((i for i, q in enumerate(self.queue) if q.get("queueId") == queue_id), -1)
        if idx < 0:
            raise PolicyError("QUEUE_NOT_FOUND", f"Queue item {queue_id} not found.")
        item = self.queue[idx]
        ts = _now_ms() if at is None else at
        meta = dict(item.get("meta") or {})
        meta.setdefault("oldName", meta.get("fileName") or "QUEUED_ENTRY")
        meta["provenance"] = f"srq-resolved:{queue_id}:{operator}"
        row = self.commit_record(corrected_parts, meta, at=ts)
        self.state["queue"].pop(idx)
        self.state["audit"] = make_audit_entry(
            self.audit,
            "SRQ_RESOLVE",
            {"queueId": queue_id, "fileId": row["id"], "operator": operator},
            at=ts,
        )
        self.save()
        return row

    def set_retention_state(
        self,
        file_id: str,
        next_state: str,
        reason: str,
        operator: str = "local-operator",
        *,
        at: Optional[int] = None,
    ) -> Dict[str, Any]:
        row = next((r for r in self.ledger if r.get("id") == file_id), None)
        if row is None:
            raise PolicyError("RETENTION_NOT_FOUND", f"Archive ID {file_id} was not found in the ledger.")
        if not verify_retention_chain(self.retention)["ok"]:
            raise PolicyError("RETENTION_CHAIN_BROKEN", "Retention hash chain is broken; refusing append.")
        if not verify_audit_chain(self.audit)["ok"]:
            raise PolicyError("AUDIT_CHAIN_BROKEN", "Audit hash chain is broken; refusing append.")
        prev_state = self.get_retention_map().get(file_id, "ACTIVE")
        ts = _now_ms() if at is None else at
        next_ret = make_retention_entry(
            self.retention,
            file_id,
            row["newName"],
            prev_state,
            next_state,
            reason,
            operator=operator,
            at=ts,
        )
        self.state["retention"] = next_ret
        self.state["audit"] = make_audit_entry(
            self.audit,
            "RETENTION_CHANGE",
            {"fileId": file_id, "from": prev_state, "to": next_state, "reason": str(reason).strip()},
            at=ts,
        )
        self.save()
        return next_ret[-1]

    def export_csv(self) -> str:
        ret_map = self.get_retention_map()
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(
            [
                "Archive ID",
                "DATE",
                "CASE",
                "TYPE",
                "TYPE2",
                "TITLE",
                "VER",
                "PRIV",
                "PRIV2",
                "ORIGIN",
                "ORIGIN2",
                "AUTHOR",
                "Canonical Filename",
                "Original Filename",
                "Intake SHA-256",
                "Retention State",
                "Chain Hash",
            ]
        )
        for r in self.ledger:
            p = r.get("parts") or {}
            writer.writerow(
                [
                    _csv_safe(r.get("id", "")),
                    _csv_safe(p.get("date", "")),
                    _csv_safe(p.get("cs", "")),
                    _csv_safe(p.get("type", "")),
                    _csv_safe(p.get("type2", "")),
                    _csv_safe(p.get("title", "")),
                    _csv_safe(p.get("ver", "")),
                    _csv_safe(p.get("priv", "")),
                    _csv_safe(p.get("priv2", "")),
                    _csv_safe(p.get("origin", "")),
                    _csv_safe(p.get("origin2", "")),
                    _csv_safe(p.get("author", "")),
                    _csv_safe(r.get("newName", "")),
                    _csv_safe(r.get("oldName", "")),
                    _csv_safe(r.get("fileHash", "")),
                    _csv_safe(ret_map.get(r.get("id", ""), "ACTIVE")),
                    _csv_safe(r.get("hash", "")),
                ]
            )
        return "\ufeff" + buf.getvalue()

    def export_jsonl(self) -> str:
        return "\n".join(json.dumps(row, ensure_ascii=False) for row in self.ledger) + ("\n" if self.ledger else "")

    def import_jsonl(self, text: str) -> Dict[str, int]:
        imported = 0
        queued = 0
        skipped = 0
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            obj = json.loads(line)
            name = obj.get("newName") or obj.get("canonicalName") or ""
            parts = obj.get("parts") or parse_name(name, self.taxonomy)
            clean = {k: parts.get(k, "") for k in SLOTS if k != "id"}
            if validate(clean, self.taxonomy)["ok"]:
                self.commit_record(
                    clean,
                    {
                        "oldName": obj.get("oldName") or name or "JSONL_IMPORT",
                        "extension": obj.get("extension") or parts.get("__extension", ""),
                        "fileHash": obj.get("fileHash") or "",
                        "provenance": "jsonl-import",
                    },
                )
                imported += 1
            elif name or clean.get("title"):
                self.enqueue("TAXONOMY_UNKNOWN", clean, {"source": "jsonl"}, {"fileName": name or "JSONL_ROW"})
                queued += 1
            else:
                skipped += 1
        return {"imported": imported, "queued": queued, "skipped": skipped}
