"""Email (.eml) & cloud-synced folder intake (Gmail, Outlook, Drive, Dropbox, OneDrive, GitHub).

Parses RFC-822 ``.eml`` files and their MIME attachments via stdlib ``email``,
hashes attachment bytes locally without ever storing raw file bytes in the ledger,
and routes conformant items to the Master Ledger or flagged items to the SRQ.
"""

from __future__ import annotations

import email
import email.policy
from pathlib import Path
from typing import Any, Dict, List, Optional

from .ai_namer import extract_snippet, local_extract, parse_eml_bytes
from .ledger import LedgerStore
from .policy import SLOTS, detect_triggers, sha256_bytes, validate

CLOUD_SOURCE_TAGS: Dict[str, str] = {
    "gmail": "EMAL.GMAL",
    "outlook": "EMAL.MSFT",
    "gdrive": "CLOD.GDRV",
    "dropbox": "CLOD.DBOX",
    "onedrive": "CLOD.ONDR",
    "github": "REPO.GTHB",
    "local": "USER.NA",
}


def ingest_eml(
    eml_path: str | Path,
    store: LedgerStore,
    *,
    source_tag: str = "EMAL.GMAL",
    intake_context: str = "",
    default_case: str = "",
    default_author: str = "",
    extract_attachments_to: Optional[str | Path] = None,
) -> Dict[str, Any]:
    """Ingests an ``.eml`` message and any MIME attachments into ``LedgerStore``."""
    path = Path(eml_path)
    raw_bytes = path.read_bytes()
    hdr = parse_eml_bytes(raw_bytes)
    msg = email.message_from_bytes(raw_bytes, policy=email.policy.default)

    committed: List[Dict[str, Any]] = []
    queued: List[Dict[str, Any]] = []
    out_dir = Path(extract_attachments_to) if extract_attachments_to is not None else None
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)

    def _record_artifact(
        name: str,
        payload: bytes,
        mime: str,
        is_attachment: bool,
    ) -> None:
        digest = sha256_bytes(payload)
        snip = extract_snippet(name, payload, mime=mime)
        ext_data = local_extract(
            name,
            file_size=len(payload),
            mime_type=mime,
            intake_source=source_tag,
            intake_context=f"{intake_context} {hdr['subject']}".strip(),
            snippet=snip["snippet"] or hdr["body"],
            email_headers={"date": hdr["date"], "from": hdr["from"], "subject": hdr["subject"]},
            default_author=default_author or hdr["from"] or "EmailSender",
            default_case=default_case,
        )
        if is_attachment:
            ext_data["type2"] = "ATTCH"
        elif ext_data["type2"] == "NA":
            ext_data["type2"] = "EMAIL"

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
                {
                    "fileName": name,
                    "extension": ext_data["extension"],
                    "fileHash": digest,
                    "sourceEmail": path.name,
                },
            )
            queued.append({"file": name, "queueId": q_item["queueId"], "trigger": primary})
            return

        row = store.commit_record(
            clean_parts,
            {
                "oldName": name,
                "extension": ext_data["extension"],
                "fileHash": digest,
                "fileSize": len(payload),
                "mimeType": mime,
                "sourceFamily": ext_data["sourceFamily"],
                "sourceSpecific": ext_data["sourceSpecific"],
                "provenance": f"cloud-intake:{source_tag}",
            },
        )
        if is_attachment and out_dir is not None:
            (out_dir / row["newName"]).write_bytes(payload)
        committed.append({"file": name, "id": row["id"], "newName": row["newName"], "sha256": digest})

    # Record the parent .eml message itself
    _record_artifact(path.name, raw_bytes, "message/rfc822", is_attachment=False)

    # Record every MIME attachment without storing bytes in the ledger
    for part in msg.walk():
        if part.get_content_disposition() != "attachment":
            continue
        att_name = part.get_filename()
        if not att_name:
            continue
        payload = part.get_payload(decode=True) or b""
        _record_artifact(att_name, payload, part.get_content_type() or "application/octet-stream", is_attachment=True)

    return {"email": path.name, "headers": hdr, "committed": committed, "queued": queued}


def ingest_cloud_folder(
    folder: str | Path,
    store: LedgerStore,
    *,
    provider: str = "gdrive",
    intake_context: str = "",
    default_case: str = "",
    default_author: str = "Operator",
) -> Dict[str, Any]:
    """Ingests a locally synced cloud folder (Drive, Dropbox, OneDrive, Gmail export, GitHub)."""
    base = Path(folder)
    if not base.is_dir():
        raise FileNotFoundError(f"Cloud intake folder not found: {base}")
    tag = CLOUD_SOURCE_TAGS.get(provider.lower(), provider if "." in provider else "CLOD.NA")

    committed: List[Dict[str, Any]] = []
    queued: List[Dict[str, Any]] = []
    for file_path in sorted(p for p in base.rglob("*") if p.is_file() and not p.name.startswith(".")):
        if file_path.suffix.lower() == ".eml":
            res = ingest_eml(
                file_path,
                store,
                source_tag=tag if tag.startswith("EMAL.") else "EMAL.GMAL",
                intake_context=intake_context,
                default_case=default_case,
                default_author=default_author,
            )
            committed.extend(res["committed"])
            queued.extend(res["queued"])
            continue

        raw = file_path.read_bytes()
        digest = sha256_bytes(raw)
        snip = extract_snippet(file_path.name, raw)
        ext_data = local_extract(
            file_path.name,
            file_size=len(raw),
            intake_source=tag,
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
                {"fileName": file_path.name, "extension": ext_data["extension"], "fileHash": digest},
            )
            queued.append({"file": file_path.name, "queueId": q_item["queueId"], "trigger": primary})
        else:
            row = store.commit_record(
                clean_parts,
                {
                    "oldName": file_path.name,
                    "extension": ext_data["extension"],
                    "fileHash": digest,
                    "fileSize": len(raw),
                    "mimeType": ext_data["mimeType"],
                    "sourceFamily": ext_data["sourceFamily"],
                    "sourceSpecific": ext_data["sourceSpecific"],
                    "provenance": f"cloud-intake:{tag}",
                },
            )
            committed.append({"file": file_path.name, "id": row["id"], "newName": row["newName"], "sha256": digest})

    return {"provider": provider, "sourceTag": tag, "committed": committed, "queued": queued}
