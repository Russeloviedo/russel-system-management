"""Esquemas versionados y estados permitidos de Component Intelligence Engine (CIE)."""

from __future__ import annotations

CIE_SCHEMA_VERSION = 1

INSPECTION_STATUSES = (
    "verified",
    "partial",
    "metadata_only",
    "blocked",
    "unavailable",
    "unsupported",
)

FILE_LIMITS = {
    "python_js_bytes": 512 * 1024,
    "shell_bytes": 256 * 1024,
    "config_bytes": 256 * 1024,
    "doc_bytes": 64 * 1024,
    "log_bytes": 64 * 1024,
    "log_lines": 300,
    "sqlite_max_tables": 50,
    "sqlite_max_cols": 100,
    "dir_max_entries": 200,
    "max_findings": 4,
    "max_base_questions": 5,
    "max_adaptive_questions": 3,
}
