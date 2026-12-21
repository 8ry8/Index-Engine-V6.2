"""Inbox directory watcher for automated V9.1.0.1 archiving and SRQ quarantine."""

from __future__ import annotations

import shutil
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from .ai_namer import extract_snippet, local_extract
from .ledger import LedgerStore
from .policy import SLOTS, detect_triggers, sha256_file, validate


def process_inbox_once(
    inbox_dir: str | Path,
    archive_dir: str | Path,
    store: LedgerStore,
    *,
    quarantine_dir: Optional[str | Path] = None,
    intake_source: str = "USER.NA",
    intake_context: str = "",
    default_author: str = "Operator",
    default_case: str = "",
) -> Dict[str, List[Dict[str, Any]]]:
    """Processes one pass of ``inbox_dir`` into ``archive_dir`` (conformant) or ``quarantine_dir`` (SRQ)."""
    inbox = Path(inbox_dir)
    archive = Path(archive_dir)
    quarantine = Path(quarantine_dir) if quarantine_dir is not None else (inbox / "_quarantine")
    archive.mkdir(parents=True, exist_ok=True)
    quarantine.mkdir(parents=True, exist_ok=True)

    ret_map = store.get_retention_map()
    active_hashes = {
        row.get("fileHash")
        for row in store.ledger
        if row.get("fileHash") and ret_map.get(row.get("id", ""), "ACTIVE") != "VOIDED"
    }

    archived: List[Dict[str, Any]] = []
    quarantined: List[Dict[str, Any]] = []
    duplicates_skipped: List[Dict[str, Any]] = []

    for item in sorted(p for p in inbox.iterdir() if p.is_file() and not p.name.startswith(".")):
        digest = sha256_file(item)
        if digest in active_hashes:
            duplicates_skipped.append({"file": item.name, "sha256": digest})
            continue
        raw = item.read_bytes()
        snip = extract_snippet(item.name, raw)
        ext_data = local_extract(
            item.name,
            file_size=len(raw),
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
        clean_parts = {k: parts[k] for k in SLOTS if k != "id"}
        check = validate(clean_parts, store.taxonomy)

        if triggers or not check["ok"]:
            primary = triggers[0] if triggers else check["errors"][0]["code"]
            q_item = store.enqueue(
                primary,
                clean_parts,
                {"triggers": triggers, "confidence": ext_data["confidence"]},
                {"fileName": item.name, "extension": ext_data["extension"], "fileHash": digest},
            )
            dest = quarantine / f"{q_item['queueId']}__{item.name}"
            shutil.move(str(item), str(dest))
            quarantined.append({"file": item.name, "queueId": q_item["queueId"], "trigger": primary, "path": str(dest)})
            continue

        row = store.commit_record(
            clean_parts,
            {
                "oldName": item.name,
                "extension": ext_data["extension"],
                "fileHash": digest,
                "fileSize": len(raw),
                "mimeType": ext_data["mimeType"],
                "sourceFamily": ext_data["sourceFamily"],
                "sourceSpecific": ext_data["sourceSpecific"],
                "provenance": "python-watcher",
            },
        )
        dest = archive / row["newName"]
        shutil.move(str(item), str(dest))
        active_hashes.add(digest)
        archived.append({"file": item.name, "id": row["id"], "newName": row["newName"], "path": str(dest)})

    return {
        "archived": archived,
        "quarantined": quarantined,
        "duplicatesSkipped": duplicates_skipped,
    }


def watch_inbox(
    inbox_dir: str | Path,
    archive_dir: str | Path,
    store: LedgerStore,
    *,
    quarantine_dir: Optional[str | Path] = None,
    once: bool = False,
    poll_seconds: float = 1.5,
    intake_source: str = "USER.NA",
    intake_context: str = "",
    default_author: str = "Operator",
    default_case: str = "",
) -> Dict[str, List[Dict[str, Any]]]:
    """Watches ``inbox_dir`` continuously (or executes one pass when ``once=True``)."""
    if once:
        return process_inbox_once(
            inbox_dir,
            archive_dir,
            store,
            quarantine_dir=quarantine_dir,
            intake_source=intake_source,
            intake_context=intake_context,
            default_author=default_author,
            default_case=default_case,
        )
    totals: Dict[str, List[Dict[str, Any]]] = {"archived": [], "quarantined": [], "duplicatesSkipped": []}
    try:
        while True:
            res = process_inbox_once(
                inbox_dir,
                archive_dir,
                store,
                quarantine_dir=quarantine_dir,
                intake_source=intake_source,
                intake_context=intake_context,
                default_author=default_author,
                default_case=default_case,
            )
            for k in totals:
                totals[k].extend(res[k])
            time.sleep(max(0.2, float(poll_seconds)))
    except KeyboardInterrupt:
        return totals
