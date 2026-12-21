"""Deterministic local heuristic extractor + optional multi-provider BYOK AI classifier.

Supports Gemini, Anthropic Claude, OpenRouter, OpenAI, and zero-cloud local Ollama
using only Python's standard library (``urllib.request``). Keys are read strictly
from environment variables and never persisted. Post-AI policy validation routes
``TITLE > 35`` or low-confidence responses to Smart Review Queue without truncation.
"""

from __future__ import annotations

import datetime as _dt
import email
import email.policy
import email.utils
import json
import mimetypes
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .policy import (
    SLOTS,
    detect_triggers,
    load_default_taxonomy,
    pascal,
    sanitize,
)

AI_PROVIDER_DEFAULTS: Dict[str, str] = {
    "gemini": "gemini-2.5-flash",
    "anthropic": "claude-sonnet-4-20250514",
    "openrouter": "google/gemma-3-27b-it:free",
    "openai": "gpt-4o-mini",
    "ollama": "llama3.2",
}

AI_ENV_KEYS: Dict[str, str] = {
    "gemini": "GEMINI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "openai": "OPENAI_API_KEY",
}

STOP_WORDS = frozenset(
    {
        "the", "and", "for", "with", "from", "this", "that", "copy", "final",
        "draft", "rev", "revised", "executed", "signed", "scan", "scanned",
        "confidential", "privileged", "pdf", "docx", "txt", "eml", "file",
    }
)

TYPE_HINTS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(transcript|deposition|hearing\s+transcript)\b", re.I), "TRAN"),
    (re.compile(r"\b(affidavit|declaration|sworn\s+statement)\b", re.I), "AFDT"),
    (re.compile(r"\b(pleading|complaint|motion|petition|brief|order)\b", re.I), "PLDG"),
    (re.compile(r"\b(lease|rental\s+agreement|tenancy)\b", re.I), "LEAS"),
    (re.compile(r"\b(recertification|income\s+review|housing\s+packet)\b", re.I), "RECT"),
    (re.compile(r"\b(medical|physician|diagnosis|hipaa|clinic|hospital)\b", re.I), "MEDC"),
    (re.compile(r"\b(tax\s+return|1040|w-?2|1099)\b", re.I), "TXRT"),
    (re.compile(r"\b(invoice|billing|statement\s+of\s+account)\b", re.I), "INVC"),
    (re.compile(r"\b(receipt|payment\s+confirmation)\b", re.I), "RCPT"),
    (re.compile(r"\b(bank\s+statement|checking|savings)\b", re.I), "BANK"),
    (re.compile(r"\b(notice|eviction|demand|subpoena)\b", re.I), "NTCE"),
    (re.compile(r"\b(letter|correspondence|memo)\b", re.I), "LTTR"),
    (re.compile(r"\b(email|e-mail|message|sms|text\s+export)\b", re.I), "MSSG"),
    (re.compile(r"\b(contract|agreement|addendum|nda)\b", re.I), "CNTR"),
    (re.compile(r"\b(photo|photograph|image|screenshot)\b", re.I), "PHOT"),
    (re.compile(r"\b(spreadsheet|workbook|ledger|budget)\b", re.I), "XLSX"),
)


def _date_from_string(text: str) -> Optional[Dict[str, Any]]:
    s = str(text or "")
    m_iso = re.search(r"(?<!\d)(19\d{2}|20\d{2})[-./_](0?[1-9]|1[0-2])[-./_](0?[1-9]|[12]\d|3[01])(?!\d)", s)
    if m_iso:
        y, mo, d = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
        try:
            _dt.date(y, mo, d)
            return {"iso": f"{y:04d}.{mo:02d}.{d:02d}", "ambiguous": False, "matched": m_iso.group(0)}
        except ValueError:
            pass
    m_compact = re.search(r"(?<!\d)(19\d{2}|20\d{2})(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])(?!\d)", s)
    if m_compact:
        y, mo, d = int(m_compact.group(1)), int(m_compact.group(2)), int(m_compact.group(3))
        try:
            _dt.date(y, mo, d)
            return {"iso": f"{y:04d}.{mo:02d}.{d:02d}", "ambiguous": False, "matched": m_compact.group(0)}
        except ValueError:
            pass
    m_slash = re.search(r"(?<!\d)(0?[1-9]|[12]\d|3[01])[-/.](0?[1-9]|[12]\d|3[01])[-/.](19\d{2}|20\d{2})(?!\d)", s)
    if m_slash:
        a, b, y = int(m_slash.group(1)), int(m_slash.group(2)), int(m_slash.group(3))
        us_ok = 1 <= a <= 12 and 1 <= b <= 31
        eu_ok = 1 <= b <= 12 and 1 <= a <= 31
        if us_ok and eu_ok and a != b:
            return {"iso": f"{y:04d}.{a:02d}.{b:02d}", "ambiguous": True, "matched": m_slash.group(0)}
        if us_ok:
            return {"iso": f"{y:04d}.{a:02d}.{b:02d}", "ambiguous": False, "matched": m_slash.group(0)}
        if eu_ok:
            return {"iso": f"{y:04d}.{b:02d}.{a:02d}", "ambiguous": False, "matched": m_slash.group(0)}
    return None


def parse_eml_bytes(raw_bytes: bytes) -> Dict[str, Any]:
    """Parses RFC-822 ``.eml`` headers and bounded body preview using stdlib ``email``."""
    msg = email.message_from_bytes(raw_bytes, policy=email.policy.default)
    date_str = ""
    raw_date = msg.get("Date")
    if raw_date:
        try:
            dt = email.utils.parsedate_to_datetime(raw_date)
            if dt.tzinfo is not None:
                dt = dt.astimezone(_dt.timezone.utc)
            date_str = f"{dt.year:04d}.{dt.month:02d}.{dt.day:02d}"
        except Exception:
            pass
    raw_from = str(msg.get("From") or "")
    real_name, addr = email.utils.parseaddr(raw_from)
    author_raw = real_name.strip() or (addr.split("@")[0] if "@" in addr else raw_from)
    subject = str(msg.get("Subject") or "").strip()

    body_parts: List[str] = []
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_disposition() == "attachment":
                continue
            if part.get_content_type() == "text/plain":
                try:
                    body_parts.append(part.get_content())
                except Exception:
                    pass
    else:
        if msg.get_content_type().startswith("text/"):
            try:
                body_parts.append(str(msg.get_content()))
            except Exception:
                pass
    body_text = re.sub(r"\s+", " ", " ".join(body_parts)).strip()[:1200]
    return {
        "date": date_str,
        "from": sanitize("author", author_raw) if author_raw else "",
        "subject": subject,
        "body": body_text,
    }


def extract_snippet(filename: str, raw_bytes: bytes, mime: str = "") -> Dict[str, Any]:
    ext = Path(filename).suffix.lstrip(".").lower()
    slice_bytes = raw_bytes[:65536]
    text = slice_bytes.decode("utf-8", errors="replace")
    result: Dict[str, Any] = {"snippet": "", "emailHeaders": None}
    if ext == "eml" or mime == "message/rfc822":
        hdr = parse_eml_bytes(raw_bytes)
        result["emailHeaders"] = {"date": hdr["date"], "from": hdr["from"], "subject": hdr["subject"]}
        result["snippet"] = (hdr["subject"] + " " + hdr["body"]).strip()[:1200]
        return result
    if ext in ("txt", "md", "csv", "json", "html", "xml", "log") or mime.startswith("text/"):
        if ext in ("html", "xml"):
            text = re.sub(r"<script[\s\S]*?</script>", " ", text, flags=re.I)
            text = re.sub(r"<style[\s\S]*?</style>", " ", text, flags=re.I)
            text = re.sub(r"<[^>]+>", " ", text)
        result["snippet"] = re.sub(r"[\x00-\x08\x0b-\x1f]+", " ", text)
        result["snippet"] = re.sub(r"\s+", " ", result["snippet"]).strip()[:1200]
        return result
    if ext == "pdf" or "pdf" in mime.lower():
        hits: List[str] = []
        m_title = re.search(r"/Title\s*\(([^()]{2,140})\)", text)
        if m_title:
            hits.append(m_title.group(1))
        for m in re.finditer(r"\(([A-Za-z0-9 ,.:;'_\-/#@]{4,120})\)", text):
            if re.search(r"[A-Za-z]{3,}", m.group(1)):
                hits.append(m.group(1))
            if len(hits) >= 24:
                break
        result["snippet"] = re.sub(r"\s+", " ", " ".join(hits)).strip()[:1200]
    return result


def local_extract(
    filename: str,
    *,
    file_size: int = 0,
    mime_type: str = "",
    intake_source: str = "USER.NA",
    intake_context: str = "",
    snippet: str = "",
    email_headers: Optional[Dict[str, str]] = None,
    default_author: str = "",
    default_case: str = "",
) -> Dict[str, Any]:
    """Deterministic local heuristic metadata extraction mirroring JS ``localExtract``."""
    full_name = str(filename or "")
    ext_match = re.search(r"\.([A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+){0,2})$", full_name)
    ext = ext_match.group(1) if ext_match else ""
    base = full_name[: -(len(ext) + 1)] if ext else full_name
    if not mime_type:
        mime_type = mimetypes.guess_type(full_name)[0] or ""

    context_str = " ".join(
        part for part in [intake_context, (email_headers or {}).get("subject", ""), snippet[:400]] if part
    )
    combined = f"{base} {context_str}".strip()
    toks = [t for t in re.split(r"[^A-Za-z0-9]+", base) if t]

    src_parts = (intake_source or "USER.NA").split(".")
    origin = src_parts[0] if src_parts and src_parts[0] else "USER"
    origin2 = src_parts[1] if len(src_parts) > 1 and src_parts[1] else "NA"

    signals = 0
    confidence = 0.08
    out: Dict[str, Any] = {
        "date": "",
        "ambiguous": False,
        "cs": sanitize("cs", default_case) if default_case else "",
        "type": "DOCU",
        "type2": "NA",
        "title": "",
        "ver": "v01",
        "priv": "CONF",
        "priv2": "NA",
        "origin": origin,
        "origin2": origin2,
        "author": sanitize("author", default_author) if default_author else "",
        "extension": ext,
        "sourceFamily": origin,
        "sourceSpecific": origin2,
        "fileSize": int(file_size),
        "mimeType": mime_type,
    }

    d = _date_from_string(base)
    if not d and email_headers and email_headers.get("date"):
        d = {"iso": email_headers["date"], "ambiguous": False, "matched": ""}
    if not d:
        d = _date_from_string(context_str)
    if d:
        out["date"] = d["iso"]
        out["ambiguous"] = bool(d["ambiguous"])
        signals += 1
        confidence += 0.30
        if d["matched"]:
            base = base.replace(d["matched"], " ")

    if email_headers and email_headers.get("from") and not out["author"]:
        out["author"] = email_headers["from"]
        signals += 1
        confidence += 0.06
        if out["type2"] == "NA":
            out["type2"] = "EMAIL"
        if out["origin"] == "USER":
            out["origin"] = "EMAL"
            out["sourceFamily"] = "EMAL"

    m_case = re.search(r"\b([A-Za-z0-9]{2,18})\s+(?:v|vs|versus)\.?\s+([A-Za-z0-9]{2,18})\b", combined, re.I)
    if m_case:
        out["cs"] = pascal(m_case.group(1)) + "V" + pascal(m_case.group(2))
        signals += 1
        confidence += 0.20
    elif not out["cs"]:
        m_matter = re.search(r"\b(?:matter|case)[:\s#-]+([A-Za-z0-9]{3,24})\b", context_str, re.I)
        if m_matter:
            out["cs"] = sanitize("cs", m_matter.group(1))
            signals += 1
            confidence += 0.14

    for pat, code in TYPE_HINTS:
        if pat.search(combined):
            out["type"] = code
            signals += 1
            confidence += 0.22
            break
    if out["type"] == "DOCU":
        if "pdf" in mime_type.lower():
            out["type"] = "PDFX"
        elif mime_type.lower().startswith("image/"):
            out["type"] = "PHOT"
        elif "spreadsheet" in mime_type.lower() or "excel" in mime_type.lower():
            out["type"] = "XLSX"

    if re.search(r"\b(scan|scanned)\b", combined, re.I):
        out["type2"] = "SCAN"
        signals += 1
        confidence += 0.05
    elif re.search(r"\b(signed|executed)\b", combined, re.I):
        out["type2"] = "SIGNED"
        signals += 1
        confidence += 0.05
    elif re.search(r"\b(email|e-mail|attachment)\b", combined, re.I):
        out["type2"] = "ATTCH" if re.search(r"attachment", combined, re.I) else "EMAIL"
        signals += 1
        confidence += 0.05
    elif re.search(r"\b(packet|compiled|bundle)\b", combined, re.I):
        out["type2"] = "COMP"
        signals += 1
        confidence += 0.05

    if re.search(r"\bdraft\b", combined, re.I):
        out["ver"] = "DRAFT"
    elif re.search(r"\bfinal\b", combined, re.I):
        out["ver"] = "FINAL"
    elif re.search(r"\b(revised|revision|rev)\b", combined, re.I):
        out["ver"] = "REV"
    elif re.search(r"\b(executed|exe)\b", combined, re.I):
        out["ver"] = "EXE"

    if re.search(r"\b(privileged|attorney[\s-]client)\b", combined, re.I):
        out["priv"] = "ATTY"
    elif re.search(r"\bwork[\s-]product\b", combined, re.I):
        out["priv"] = "WORK"
    if re.search(r"\b(hipaa|medical|health)\b", combined, re.I):
        out["priv"] = "MEDI"
        out["priv2"] = "HLTH"
        signals += 1
        confidence += 0.05
    if re.search(r"\b(tax|1040|1099|w-?2)\b", combined, re.I):
        out["priv"] = "TAXA"
        out["priv2"] = "SSN" if re.search(r"\bssn\b", combined, re.I) else "TAX"
    elif re.search(r"\b(ssn|social\s+security\s+number)\b", combined, re.I):
        out["priv2"] = "SSN"
    elif re.search(r"\b(benefit|voucher)\b", combined, re.I):
        out["priv2"] = "BENF"

    if re.search(r"\b(opposing|defendant)\b", combined, re.I):
        out["origin"] = "OPPS"
    if re.search(r"\b(court|clerk|filed)\b", combined, re.I):
        out["origin"] = "COUR"
    if re.search(r"\b(gmail|gdrv|google[\s.]drive)\b", combined, re.I):
        is_gmail = bool(re.search(r"gmail", combined, re.I))
        out["origin"] = "EMAL" if is_gmail else "CLOD"
        out["origin2"] = "GMAL" if is_gmail else "GDRV"
    elif re.search(r"\b(outlook|onedrive|msft)\b", combined, re.I):
        is_outlook = bool(re.search(r"outlook", combined, re.I))
        out["origin"] = "EMAL" if is_outlook else "CLOD"
        out["origin2"] = "MSFT"
    elif re.search(r"\b(github|repository)\b", combined, re.I):
        out["origin"] = "REPO"
        out["origin2"] = "GTHB"
    elif re.search(r"\b(homes\s+for\s+good|hfgd)\b", combined, re.I):
        out["origin"] = "HOUS"
        out["origin2"] = "HFGD"

    residual = [tk for tk in toks if len(tk) > 2 and tk.lower() not in STOP_WORDS and not tk.isdigit()]
    if not residual and email_headers and email_headers.get("subject"):
        residual = [
            tk for tk in re.split(r"[^A-Za-z0-9]+", email_headers["subject"])
            if len(tk) > 2 and tk.lower() not in STOP_WORDS
        ]
    out["title"] = pascal(" ".join(residual[:10]))

    confidence += min(0.12, signals * 0.03)
    if not out["date"]:
        confidence -= 0.18
    if not out["cs"]:
        confidence -= 0.08
    if not signals:
        confidence -= 0.08
    out["confidence"] = round(max(0.0, min(0.97, confidence)), 4)
    return out


def _build_ai_prompt(filename: str, snippet: str, context: str, taxonomy: Dict[str, Dict[str, str]]) -> str:
    allowed = {k: sorted(v.keys()) for k, v in taxonomy.items()}
    return (
        "Return ONLY a JSON object with keys: date (YYYY.MM.DD or empty), cs (PascalCase <=24), "
        "type, type2, title (PascalCase, NEVER truncate if >35), ver, priv, priv2, origin, origin2, author (PascalCase <=24), confidence (0..1).\n"
        "Rule: NA is allowed ONLY in type2, priv2, origin2.\n"
        f"Controlled vocabularies: {json.dumps(allowed)}\n"
        f"Filename: {filename}\n"
        f"Context: {context}\n"
        f"Snippet: {snippet[:1000]}"
    )


def classify_with_ai(
    filename: str,
    *,
    snippet: str = "",
    context: str = "",
    provider: str = "ollama",
    model: Optional[str] = None,
    api_key: Optional[str] = None,
    taxonomy: Optional[Dict[str, Dict[str, str]]] = None,
    timeout: int = 30,
) -> Dict[str, Any]:
    """Calls the configured AI provider via stdlib ``urllib`` and enforces post-AI validation."""
    prov = provider.lower().strip()
    if prov not in AI_PROVIDER_DEFAULTS:
        raise ValueError(f"Unsupported AI provider: {provider}")
    mdl = model or AI_PROVIDER_DEFAULTS[prov]
    tax = taxonomy if taxonomy is not None else load_default_taxonomy()
    prompt = _build_ai_prompt(filename, snippet, context, tax)

    key = api_key or (os.environ.get(AI_ENV_KEYS[prov], "") if prov in AI_ENV_KEYS else "")
    if prov != "ollama" and not key:
        raise RuntimeError(f"Missing API key for {prov}. Set {AI_ENV_KEYS[prov]} in your environment.")

    headers = {"Content-Type": "application/json"}
    if prov == "gemini":
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{mdl}:generateContent?key={key}"
        body = {"contents": [{"parts": [{"text": prompt}]}]}
    elif prov == "anthropic":
        url = "https://api.anthropic.com/v1/messages"
        headers["x-api-key"] = key
        headers["anthropic-version"] = "2023-06-01"
        body = {"model": mdl, "max_tokens": 512, "messages": [{"role": "user", "content": prompt}]}
    elif prov == "openrouter":
        url = "https://openrouter.ai/api/v1/chat/completions"
        headers["Authorization"] = f"Bearer {key}"
        body = {"model": mdl, "messages": [{"role": "user", "content": prompt}]}
    elif prov == "openai":
        url = "https://api.openai.com/v1/chat/completions"
        headers["Authorization"] = f"Bearer {key}"
        body = {"model": mdl, "messages": [{"role": "user", "content": prompt}]}
    else:  # ollama
        base = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
        url = f"{base}/api/chat"
        body = {"model": mdl, "stream": False, "messages": [{"role": "user", "content": prompt}]}

    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = json.loads(resp.read().decode("utf-8"))

    if prov == "gemini":
        text = raw["candidates"][0]["content"]["parts"][0]["text"]
    elif prov == "anthropic":
        text = raw["content"][0]["text"]
    elif prov == "ollama":
        text = raw["message"]["content"]
    else:
        text = raw["choices"][0]["message"]["content"]

    m_json = re.search(r"\{[\s\S]*\}", text)
    if not m_json:
        raise ValueError("AI provider did not return a JSON object.")
    parsed = json.loads(m_json.group(0))
    sanitized = {k: sanitize(k, parsed.get(k, "")) for k in SLOTS if k != "id"}
    for sec in ("type2", "priv2", "origin2"):
        if not sanitized[sec]:
            sanitized[sec] = "NA"
    conf = float(parsed.get("confidence", 0.5))
    triggers = detect_triggers(sanitized, {"confidence": conf}, tax)
    return {"parts": sanitized, "confidence": conf, "triggers": triggers, "provider": prov, "model": mdl}
