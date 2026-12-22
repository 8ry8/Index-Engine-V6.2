"""EFNAI Index Engine V9.1.0.1 — Stdlib-only Python automation suite.

Implements full byte-exact policy, taxonomy, hash-chain, retention, batch
renaming, inbox watching, email/cloud intake, SQLite FTS5 archive search,
governance anomaly detection, case-package ZIP bundling, and scheduled audit
automation aligned with the canonical V9.1.0.1 browser/native SPA.
"""

__version__ = "9.1.0.1"

from .policy import (
    ARITY,
    DELIM,
    GENESIS,
    RETENTION_STATES,
    SLOTS,
    TOTAL_FIELDS,
    PolicyError,
    build_filename,
    build_name,
    code_allowed,
    detect_triggers,
    disambiguate,
    load_default_taxonomy,
    load_v8_legal_pack,
    next_id_full,
    normalize_extension,
    parse_name,
    pascal,
    row_hash,
    sanitize,
    stable_stringify,
    to_ascii,
    validate,
)
from .ledger import LedgerStore

__all__ = [
    "__version__",
    "ARITY",
    "DELIM",
    "GENESIS",
    "RETENTION_STATES",
    "SLOTS",
    "TOTAL_FIELDS",
    "PolicyError",
    "LedgerStore",
    "build_filename",
    "build_name",
    "code_allowed",
    "detect_triggers",
    "disambiguate",
    "load_default_taxonomy",
    "load_v8_legal_pack",
    "next_id_full",
    "normalize_extension",
    "parse_name",
    "pascal",
    "row_hash",
    "sanitize",
    "stable_stringify",
    "to_ascii",
    "validate",
]
