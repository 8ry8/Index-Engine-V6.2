"""Canonical EFNAI V9.1.0.1 12-part nomenclature & hash-chain policy engine.

Mirrors the exact rules of ``v9/index.html`` using the shared ``taxonomy/*.json``
dictionaries as the single source of truth.
"""

from __future__ import annotations

import copy
import datetime as _dt
import hashlib
import json
import re
import unicodedata
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

DELIM = "."
ARITY = 12
TOTAL_FIELDS = 14
GENESIS = "0" * 64
MAX_FILENAME_LEN = 180
TITLE_MAX = 35

RETENTION_STATES: Tuple[str, ...] = (
    "ACTIVE",
    "ARCHIVED",
    "UNDER_HOLD",
    "REVIEW_FOR_RETENTION",
    "VOIDED",
    "REDACTED_MASTER",
)

SENSITIVE_PRIV2 = frozenset(
    {"PII", "FIN", "HLTH", "SSN", "PASS", "MINR", "DISC", "LITG", "TAX", "BKNG", "AUTH", "ENCD", "HOLD"}
)
SENSITIVE_TYPES = frozenset(
    {"MEDC", "MLAB", "PRSC", "MINS", "TXRT", "TXWS", "SSCR", "PASS", "FRDC", "DEPO", "DISC", "INTR", "RFPD", "SUBP"}
)

RESERVED_NAMES = frozenset(
    [
        "CON", "PRN", "AUX", "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    ]
)

ILLEGAL_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]')
NON_ALNUM_SPACE_RE = re.compile(r"[^A-Za-z0-9 ]+")
SPLIT_TOKEN_RE = re.compile(r"[\s_\-]+")
ISO_DATE_RE = re.compile(r"^(\d{4})\.(\d{2})\.(\d{2})$")
VER_NUM_RE = re.compile(r"^v(\d{1,2})$", re.IGNORECASE)
VER_VALID_RE = re.compile(r"^(?:v(?:0[1-9]|[1-9]\d)|DRAFT|FINAL|REV|EXE)$")
EXT_VALID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*(?:\.[A-Za-z0-9][A-Za-z0-9_-]*){0,2}$")
EXT_PART_RE = re.compile(r"^[A-Za-z0-9_-]{1,16}$")
FILE_ID_RE = re.compile(r"^FILE(\d{6,8})$")

VER_MAP = {
    "FINAL": "FINAL",
    "DRAFT": "DRAFT",
    "REV": "REV",
    "REVISED": "REV",
    "REVISION": "REV",
    "EXE": "EXE",
    "EXECUTED": "EXE",
}

SEGMENTS: Tuple[Dict[str, Any], ...] = (
    {"n": 1, "key": "date", "label": "Date", "group": "base", "max": 10, "re": re.compile(r"^\d{4}\.\d{2}\.\d{2}$"), "required": True, "width": 3, "ph": "2024.11.11"},
    {"n": 2, "key": "cs", "label": "Case / Matter", "group": "base", "max": 24, "re": re.compile(r"^[A-Za-z0-9]{1,24}$"), "required": True, "width": 1, "ph": "SanchezHousing"},
    {"n": 3, "key": "type", "label": "TYPE · primary", "group": "code", "max": 8, "re": re.compile(r"^[A-Z0-9]{2,8}$"), "required": True, "width": 1, "taxonomy": "types", "ph": "RECT"},
    {"n": 4, "key": "type2", "label": "TYPE2 · secondary", "group": "secondary", "max": 8, "re": re.compile(r"^[A-Z0-9]{2,8}$"), "required": True, "default": "NA", "width": 1, "taxonomy": "types2", "ph": "COMP"},
    {"n": 5, "key": "title", "label": "TITLE", "group": "base", "max": 35, "re": re.compile(r"^[A-Za-z0-9]{1,256}$"), "required": True, "width": 1, "ph": "AnnualIncomeReviewPacket"},
    {"n": 6, "key": "ver", "label": "VER · version/state", "group": "code", "max": 8, "re": VER_VALID_RE, "required": True, "width": 1, "taxonomy": "versions", "ph": "FINAL"},
    {"n": 7, "key": "priv", "label": "PRIV · primary", "group": "code", "max": 8, "re": re.compile(r"^[A-Z0-9]{2,8}$"), "required": True, "width": 1, "taxonomy": "privs", "ph": "CONF"},
    {"n": 8, "key": "priv2", "label": "PRIV2 · secondary", "group": "secondary", "max": 8, "re": re.compile(r"^[A-Z0-9]{2,8}$"), "required": True, "default": "NA", "width": 1, "taxonomy": "privs2", "ph": "BENF"},
    {"n": 9, "key": "origin", "label": "ORIGIN · primary", "group": "code", "max": 8, "re": re.compile(r"^[A-Z0-9]{2,8}$"), "required": True, "width": 1, "taxonomy": "origins", "ph": "HOUS"},
    {"n": 10, "key": "origin2", "label": "ORIGIN2 · secondary", "group": "secondary", "max": 8, "re": re.compile(r"^[A-Z0-9]{2,8}$"), "required": True, "default": "NA", "width": 1, "taxonomy": "origins2", "ph": "HFGD"},
    {"n": 11, "key": "author", "label": "AUTHOR", "group": "base", "max": 24, "re": re.compile(r"^[A-Za-z0-9]{2,24}$"), "required": True, "width": 1, "ph": "BKing"},
    {"n": 12, "key": "id", "label": "Immutable archive ID", "group": "id", "max": 12, "re": FILE_ID_RE, "required": True, "assigned": True, "width": 1, "ph": "FILE00000042"},
)

SLOTS: Tuple[str, ...] = tuple(seg["key"] for seg in SEGMENTS)
SEGMENT_BY_KEY: Dict[str, Dict[str, Any]] = {seg["key"]: seg for seg in SEGMENTS}
TAXONOMY_SLOT_TO_CAT: Dict[str, str] = {
    "type": "types",
    "type2": "types2",
    "ver": "versions",
    "priv": "privs",
    "priv2": "privs2",
    "origin": "origins",
    "origin2": "origins2",
}
TAXONOMY_FILE_MAP: Dict[str, str] = {
    "types": "types.json",
    "types2": "types2.json",
    "versions": "versions.json",
    "privs": "privileges.json",
    "privs2": "privileges2.json",
    "origins": "origins.json",
    "origins2": "origins2.json",
}

CODES: Dict[str, str] = {
    "ARITY": "Structural: parsed slot count != 12 (INV-NOM-07).",
    "REQUIRED": "Required slot is empty.",
    "PATTERN": "Value does not match the slot pattern.",
    "OVERFLOW": "Title exceeds 35 characters — the record requires human review (INV-SRQ-02).",
    "DATE_UNKNOWN": "No reference date could be determined (INV-SRQ-01).",
    "DATE_AMBIG": "Date is ambiguous — both MM/DD and DD/MM readings are valid (U-02).",
    "DATE_IMPLAUS": "Date is outside the plausible range.",
    "RESERVED": "Value collides with a reserved OS device name (U-09).",
    "EMPTY_EXT": "A secondary slot is empty; the master requires a value or NA.",
    "TAXONOMY": "Value is not present in the V9.1.0.1 controlled dictionary.",
    "ARITY_OVERFLOW": "A legacy name has unclassified extra segments; route it to review.",
    "ID_EXHAUSTED": "The eight-digit immutable FILE ID space is exhausted.",
    "SEQ_EXHAUSTED": "The review-queue sequence space is exhausted.",
}

TRIGGERS = frozenset(
    {
        "TITLE_OVERFLOW",
        "DATE_UNKNOWN",
        "DATE_AMBIGUOUS",
        "DATE_IMPLAUSIBLE",
        "LOW_CONFIDENCE",
        "EXTENSION_REQUIRED",
        "TAXONOMY_UNKNOWN",
        "ARITY_OVERFLOW",
        "ID_EXHAUSTED",
        "DISAMBIGUATION_OVERFLOW",
        "FILENAME_OVERFLOW",
        "INTEGRITY_FAILED",
        "RESERVED_NAME",
    }
)


class PolicyError(Exception):
    """Structured policy violation carrying a canonical EFNAI error code."""

    def __init__(self, code: str, detail: str = "") -> None:
        self.code = code
        self.detail = detail or CODES.get(code, "")
        super().__init__(f"{code} — {self.detail}" if self.detail else code)


def _repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _taxonomy_dir(taxonomy_dir: Optional[Path] = None) -> Path:
    return Path(taxonomy_dir) if taxonomy_dir is not None else (_repo_root() / "taxonomy")


_CACHED_DEFAULT_TAX: Optional[Dict[str, Dict[str, str]]] = None


def load_default_taxonomy(taxonomy_dir: Optional[Path] = None) -> Dict[str, Dict[str, str]]:
    """Loads the 7 master V9.1.0.1 taxonomy dictionaries (166 codes total)."""
    global _CACHED_DEFAULT_TAX
    if taxonomy_dir is None and _CACHED_DEFAULT_TAX is not None:
        return copy.deepcopy(_CACHED_DEFAULT_TAX)
    base = _taxonomy_dir(taxonomy_dir)
    result: Dict[str, Dict[str, str]] = {}
    for cat, filename in TAXONOMY_FILE_MAP.items():
        data = json.loads((base / filename).read_text(encoding="utf-8"))
        result[cat] = dict(data["codes"])
    if taxonomy_dir is None:
        _CACHED_DEFAULT_TAX = copy.deepcopy(result)
    return result


def load_v8_legal_pack(
    taxonomy: Optional[Dict[str, Dict[str, str]]] = None,
    taxonomy_dir: Optional[Path] = None,
) -> Tuple[Dict[str, Dict[str, str]], int]:
    """Merges the audited 28-code V8 Litigation & Discovery pack into a taxonomy dict."""
    tax = copy.deepcopy(taxonomy) if taxonomy is not None else load_default_taxonomy(taxonomy_dir)
    pack_path = _taxonomy_dir(taxonomy_dir) / "extensions_v8_legal.json"
    pack = json.loads(pack_path.read_text(encoding="utf-8"))
    added = 0
    for cat, mapping in pack.get("slots", {}).items():
        bucket = tax.setdefault(cat, {})
        for code, desc in mapping.items():
            if code not in bucket:
                bucket[code] = desc
                added += 1
    return tax, added


def to_ascii(value: Any) -> str:
    text = "" if value is None else str(value)
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def pascal(value: Any) -> str:
    cleaned = ILLEGAL_RE.sub(" ", to_ascii(value))
    cleaned = NON_ALNUM_SPACE_RE.sub(" ", cleaned)
    tokens = [tok for tok in SPLIT_TOKEN_RE.split(cleaned) if tok]
    joined = "".join(tok[0].upper() + tok[1:] for tok in tokens)
    return re.sub(r"[^A-Za-z0-9]", "", joined)


def guard(value: Any) -> str:
    out = re.sub(r"[. ]+$", "", "" if value is None else str(value))
    if out.upper() in RESERVED_NAMES:
        out = out + "_"
    return out


def sanitize(slot: str, raw: Any) -> str:
    seg = SEGMENT_BY_KEY.get(slot)
    if seg is None:
        return "" if raw is None else str(raw)
    v = ("" if raw is None else str(raw)).strip()
    if slot == "date":
        v = re.sub(r"[-/]", ".", v)
        m = re.match(r"^(\d{4})\.(\d{1,2})\.(\d{1,2})$", v)
        if m:
            v = f"{m.group(1)}.{int(m.group(2)):02d}.{int(m.group(3)):02d}"
        return guard(v)
    if seg["group"] == "id":
        return guard(v.upper())
    if slot == "ver":
        v = re.sub(r"\s", "", v)
        m_num = VER_NUM_RE.match(v)
        if m_num:
            return "v" + m_num.group(1).zfill(2)
        up = re.sub(r"[^A-Z]", "", v.upper())
        return VER_MAP.get(up, up[:8])
    if slot in ("type", "type2", "priv", "priv2", "origin", "origin2"):
        return re.sub(r"[^A-Z0-9]", "", v.upper())
    if slot == "author":
        return guard(pascal(v)[: seg["max"]])
    out = guard(pascal(v))
    if slot == "title":
        return out
    return out[: seg["max"]] if len(out) > seg["max"] else out


def normalize_extension(value: Any) -> str:
    ext = ("" if value is None else str(value)).strip().lstrip(".")
    if not ext:
        return ""
    if len(ext) > 32 or not EXT_VALID_RE.match(ext):
        raise PolicyError("EXTENSION", "Use a plain file suffix such as pdf, docx, or tar.gz.")
    return ext


def code_allowed(slot: str, code: str, taxonomy: Optional[Dict[str, Dict[str, str]]] = None) -> bool:
    if slot == "ver":
        return bool(VER_VALID_RE.match(code or ""))
    cat = TAXONOMY_SLOT_TO_CAT.get(slot)
    if not cat:
        return True
    tax = taxonomy if taxonomy is not None else load_default_taxonomy()
    bucket = tax.get(cat, {})
    if isinstance(bucket, dict):
        return code in bucket
    return any(item.get("code") == code for item in bucket)


def build_name(parts: Dict[str, Any], *, placeholder: bool = False, extension: str = "") -> str:
    missing = [
        seg["label"]
        for seg in SEGMENTS
        if seg.get("required") and not seg.get("assigned") and not parts.get(seg["key"])
    ]
    if missing:
        raise PolicyError("REQUIRED", "Missing: " + ", ".join(missing))
    fields: List[str] = []
    for seg in SEGMENTS:
        v = parts.get(seg["key"])
        if not v and seg.get("assigned"):
            if not placeholder:
                raise PolicyError("REQUIRED", f"Missing: {seg['label']}")
            fields.append(seg["ph"])
        else:
            fields.append(str(v))
    name = DELIM.join(fields)
    if extension:
        return f"{name}.{normalize_extension(extension)}"
    return name


def build_filename(parts: Dict[str, Any], extension: str = "", *, placeholder: bool = False) -> str:
    return build_name(parts, placeholder=placeholder, extension=normalize_extension(extension))


def parse_name(name: str, taxonomy: Optional[Dict[str, Dict[str, str]]] = None) -> Dict[str, Any]:
    all_fields = ("" if name is None else str(name)).split(DELIM)
    ext = ""
    f = all_fields
    if len(all_fields) >= TOTAL_FIELDS and FILE_ID_RE.match(all_fields[TOTAL_FIELDS - 1]):
        tail = all_fields[TOTAL_FIELDS:]
        if len(tail) <= 3 and all(EXT_PART_RE.match(tok) for tok in tail):
            ext = DELIM.join(tail)
            f = all_fields[:TOTAL_FIELDS]

    out: Dict[str, Any] = {}
    cursor = 0
    for seg in SEGMENTS:
        width = seg["width"]
        out[seg["key"]] = DELIM.join(f[cursor : cursor + width]) if len(f) >= cursor + width else ""
        cursor += width

    out["__fields"] = len(f)
    out["__fileFields"] = len(all_fields)
    out["__extension"] = ext
    out["__arity"] = ARITY

    conformant = len(f) == TOTAL_FIELDS
    if conformant:
        for seg in SEGMENTS:
            val = out[seg["key"]] or ""
            if not seg["re"].match(val):
                conformant = False
                break
            if seg["key"] == "title" and len(val) > TITLE_MAX:
                conformant = False
                break
            if seg.get("taxonomy") and not code_allowed(seg["key"], val, taxonomy):
                conformant = False
                break
    if conformant and ext:
        if not re.match(r"^[A-Za-z0-9_-]{1,16}(?:\.[A-Za-z0-9_-]{1,16}){0,2}$", ext):
            conformant = False
    out["__conformant"] = conformant
    return out


def validate(
    parts: Dict[str, Any],
    taxonomy: Optional[Dict[str, Dict[str, str]]] = None,
) -> Dict[str, Any]:
    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []
    for seg in SEGMENTS:
        if seg.get("assigned"):
            continue
        key = seg["key"]
        v = parts.get(key)
        if not v:
            if seg.get("required"):
                errors.append({"slot": key, "code": "REQUIRED", "msg": CODES["REQUIRED"]})
            else:
                warnings.append({"slot": key, "code": "EMPTY_EXT", "msg": CODES["EMPTY_EXT"]})
            continue
        val = str(v)
        if not seg["re"].match(val):
            errors.append({"slot": key, "code": "PATTERN", "msg": f"{CODES['PATTERN']} → {val}"})
        if seg.get("taxonomy") and key != "ver" and not code_allowed(key, val, taxonomy):
            errors.append({"slot": key, "code": "TAXONOMY", "msg": f"{CODES['TAXONOMY']} → {val}"})
        if key == "title" and len(val) > TITLE_MAX:
            errors.append(
                {
                    "slot": "title",
                    "code": "TITLE_OVERFLOW",
                    "msg": CODES["OVERFLOW"],
                    "detected": {"chars": len(val), "limit": TITLE_MAX, "excess": len(val) - TITLE_MAX},
                }
            )

    date_val = str(parts.get("date") or "")
    if date_val and ISO_DATE_RE.match(date_val):
        y, mo, d = int(date_val[0:4]), int(date_val[5:7]), int(date_val[8:10])
        max_y = _dt.date.today().year + 5
        valid_cal = False
        if 1900 <= y <= max_y and 1 <= mo <= 12 and 1 <= d <= 31:
            try:
                _dt.date(y, mo, d)
                valid_cal = True
            except ValueError:
                valid_cal = False
        if not valid_cal:
            errors.append({"slot": "date", "code": "DATE_IMPLAUS", "msg": f"{CODES['DATE_IMPLAUS']} → {date_val}"})
    elif date_val:
        errors.append({"slot": "date", "code": "DATE_UNKNOWN", "msg": CODES["DATE_UNKNOWN"]})

    for key in ("type", "ver", "priv", "origin", "author", "cs", "title", "date", "id"):
        if parts.get(key) == "NA":
            errors.append({"slot": key, "code": "PATTERN", "msg": "NA is reserved for TYPE2, PRIV2, and ORIGIN2."})

    for seg in SEGMENTS:
        v = parts.get(seg["key"])
        if v and str(v).upper() in RESERVED_NAMES:
            warnings.append({"slot": seg["key"], "code": "RESERVED", "msg": CODES["RESERVED"]})

    return {"ok": len(errors) == 0, "errors": errors, "warnings": warnings}


def detect_triggers(
    parts: Dict[str, Any],
    meta: Optional[Dict[str, Any]] = None,
    taxonomy: Optional[Dict[str, Dict[str, str]]] = None,
) -> List[str]:
    hits: List[str] = []
    v = validate(parts, taxonomy)
    for err in v["errors"]:
        code = "TAXONOMY_UNKNOWN" if err["code"] == "TAXONOMY" else err["code"]
        if err["code"] == "REQUIRED" and err["slot"] in ("type2", "priv2", "origin2"):
            code = "EXTENSION_REQUIRED"
        if err["code"] == "DATE_IMPLAUS":
            code = "DATE_IMPLAUSIBLE"
        if err["slot"] == "title" and err["code"] == "PATTERN":
            code = "TITLE_OVERFLOW"
        if code in TRIGGERS and code not in hits:
            hits.append(code)
    for warn in v["warnings"]:
        code = "RESERVED_NAME" if warn["code"] == "RESERVED" else warn["code"]
        if code in TRIGGERS and code not in hits:
            hits.append(code)
    if parts.get("ambiguous") and "DATE_AMBIGUOUS" not in hits:
        hits.append("DATE_AMBIGUOUS")
    if parts.get("date") == "0000.00.00" and "DATE_UNKNOWN" not in hits:
        hits.append("DATE_UNKNOWN")
    if meta and isinstance(meta.get("confidence"), (int, float)) and meta["confidence"] < 0.55:
        if "LOW_CONFIDENCE" not in hits:
            hits.append("LOW_CONFIDENCE")
    return hits


def key_tuple(parts: Dict[str, Any]) -> Tuple[str, ...]:
    return tuple(
        str(parts.get(k) or "").upper()
        for k in ("date", "cs", "type", "type2", "title", "ver", "priv", "priv2", "origin", "origin2", "author")
    )


def collision_count(parts: Dict[str, Any], ledger: Sequence[Dict[str, Any]]) -> int:
    target = key_tuple(parts)
    return sum(1 for row in ledger if row.get("parts") and key_tuple(row["parts"]) == target)


def disambiguate(parts: Dict[str, Any], ledger: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    n = collision_count(parts, ledger)
    if n == 0:
        return {"parts": dict(parts), "n": 0, "changed": False}
    base = str(parts.get("title") or "NOTITLE")
    ordinal = n + 1
    while True:
        copy_parts = dict(parts)
        copy_parts["title"] = f"{base}Part{ordinal}"
        if len(copy_parts["title"]) > TITLE_MAX:
            return {"parts": copy_parts, "n": n, "changed": True, "titleOverflow": True, "ordinal": ordinal}
        if collision_count(copy_parts, ledger) == 0:
            return {"parts": copy_parts, "n": n, "changed": True, "ordinal": ordinal}
        ordinal += 1


def next_id(ledger: Sequence[Dict[str, Any]], high_water: int = 0) -> str:
    max_id = int(high_water or 0)
    for row in ledger:
        m = FILE_ID_RE.match(str(row.get("id") or ""))
        if m:
            max_id = max(max_id, int(m.group(1)))
    if max_id >= 99_999_999:
        raise PolicyError("ID_EXHAUSTED")
    return f"{max_id + 1:08d}"


def next_id_full(ledger: Sequence[Dict[str, Any]], high_water: int = 0) -> str:
    return "FILE" + next_id(ledger, high_water)


def stable_stringify(value: Any) -> str:
    """Produces compact sorted-key UTF-8 JSON matching JS ``stableStringify`` byte-for-byte."""
    if value is None or isinstance(value, (bool, int, str)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if isinstance(value, float):
        if value.is_integer():
            return json.dumps(int(value), ensure_ascii=False, separators=(",", ":"))
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if isinstance(value, (list, tuple)):
        return "[" + ",".join(stable_stringify(item) for item in value) + "]"
    if isinstance(value, dict):
        keys = sorted(str(k) for k in value.keys())
        items = [
            f"{json.dumps(k, ensure_ascii=False, separators=(',', ':'))}:{stable_stringify(value[k])}"
            for k in keys
        ]
        return "{" + ",".join(items) + "}"
    return json.dumps(str(value), ensure_ascii=False, separators=(",", ":"))


def sha256_utf8(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def legacy_row_hash(prev: str, row_id: str, name: str, ts: Any) -> str:
    return sha256_utf8("|".join([str(prev), str(row_id), str(name), str(ts)]))


def row_hash(prev: str, row: Dict[str, Any]) -> str:
    """Computes V2 hash-chain digest matching JS ``rowHash(prev, row)`` byte-for-byte."""
    covered = {k: v for k, v in row.items() if k not in ("hash", "prevHash")}
    return sha256_utf8(f"{prev}|{stable_stringify(covered)}")
