"""Motor centralizado de privacidad, sanitización recursiva y protección anti-inyección (RCE 2.0)."""

from __future__ import annotations

import os
import re
from typing import Any

from rsm_core.store import HOME

_SENSITIVE_FIELD_NAMES = {
    "api_key",
    "apikey",
    "token",
    "secret",
    "password",
    "passwd",
    "credential",
    "credentials",
    "cookie",
    "cookies",
    "auth",
    "authorization",
    "private_key",
    "ssh_key",
    "serial",
}

_TOKEN_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9_-]{8,}", re.I),
    re.compile(r"AIza[0-9A-Za-z_-]{16,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{16,}"),
    re.compile(r"nvapi-[A-Za-z0-9_-]{12,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9._-]{8,}", re.I),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"https?://[^/\s:@]+:[^/\s@]+@[^\s]+", re.I),
    re.compile(r"(?i)\b(api[_-]?key|token|secret|password|passwd|cookie)\s*[:=]\s*[^\s,;\"']+"),
)

# IPv6 (completa y comprimida ::), IPv4, correos y rutas personales sin confundir horas HH:MM:SS ni versiones X.Y.Z
_IPV6_RE = re.compile(
    r"(?<![A-Za-z0-9:])(?:"
    r"(?:[0-9a-fA-F]{1,4}:){7}[0-9a-fA-F]{1,4}|"
    r"(?:[0-9a-fA-F]{1,4}:){1,7}:|"
    r"(?:[0-9a-fA-F]{1,4}:){1,6}:[0-9a-fA-F]{1,4}|"
    r"(?:[0-9a-fA-F]{1,4}:){1,5}(?::[0-9a-fA-F]{1,4}){1,2}|"
    r"(?:[0-9a-fA-F]{1,4}:){1,4}(?::[0-9a-fA-F]{1,4}){1,3}|"
    r"(?:[0-9a-fA-F]{1,4}:){1,3}(?::[0-9a-fA-F]{1,4}){1,4}|"
    r"(?:[0-9a-fA-F]{1,4}:){1,2}(?::[0-9a-fA-F]{1,4}){1,5}|"
    r"[0-9a-fA-F]{1,4}:(?::[0-9a-fA-F]{1,4}){1,6}|"
    r"::(?:[0-9a-fA-F]{1,4}:){0,5}[0-9a-fA-F]{1,4}|"
    r"::1|"
    r"::(?:ffff:)?(?:\d{1,3}\.){3}\d{1,3}"
    r")(?![A-Za-z0-9:])"
)

_PII_PATTERNS = (
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[CORREO_OCULTO]"),
    (_IPV6_RE, "[IPV6_OCULTA]"),
    (re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b"), "[IPV4_OCULTA]"),
    (re.compile(r"/(?:home|Users)/[A-Za-z0-9._-]+"), "[RUTA_USUARIO]"),
)


def sanitize_text(text: Any, redact_sensitive: bool = False, excluded_log: list[str] | None = None) -> str:
    s = str(text if text is not None else "")
    for pat in _TOKEN_PATTERNS:
        if pat.search(s):
            s = pat.sub("[CREDENCIAL_OCULTA]", s)
            if excluded_log is not None and "Credencial/token" not in excluded_log:
                excluded_log.append("Credencial/token")
    if redact_sensitive:
        home_str = str(HOME)
        user_str = os.getenv("USER") or HOME.name
        host_str = os.uname().nodename
        if home_str and home_str != "/" and home_str in s:
            s = s.replace(home_str, "[RUTA_PERSONAL]")
            if excluded_log is not None and "Ruta personal" not in excluded_log:
                excluded_log.append("Ruta personal")
        if user_str and re.search(rf"\b{re.escape(user_str)}\b", s):
            s = re.sub(rf"\b{re.escape(user_str)}\b", "[USUARIO]", s)
            if excluded_log is not None and "Nombre de usuario" not in excluded_log:
                excluded_log.append("Nombre de usuario")
        if host_str and re.search(rf"\b{re.escape(host_str)}\b", s):
            s = re.sub(rf"\b{re.escape(host_str)}\b", "[EQUIPO]", s)
            if excluded_log is not None and "Hostname" not in excluded_log:
                excluded_log.append("Hostname")
        for pat, rep in _PII_PATTERNS:
            if pat.search(s):
                s = pat.sub(rep, s)
                if excluded_log is not None and rep not in excluded_log:
                    excluded_log.append(rep)
    return s


def sanitize_recursive(obj: Any, redact_sensitive: bool = False, excluded_log: list[str] | None = None) -> Any:
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            kl = str(k).lower()
            if kl in _SENSITIVE_FIELD_NAMES or any(x in kl for x in ("api_key", "secret", "password", "token")):
                out[k] = "[CREDENCIAL_EXCLUIDA]"
                if excluded_log is not None and f"Campo {k}" not in excluded_log:
                    excluded_log.append(f"Campo {k}")
            else:
                out[k] = sanitize_recursive(v, redact_sensitive=redact_sensitive, excluded_log=excluded_log)
        return out
    if isinstance(obj, list):
        return [sanitize_recursive(x, redact_sensitive=redact_sensitive, excluded_log=excluded_log) for x in obj]
    if isinstance(obj, str):
        return sanitize_text(obj, redact_sensitive=redact_sensitive, excluded_log=excluded_log)
    return obj


def sanitize_prompt_final(prompt: str, redact_sensitive: bool = False, excluded_log: list[str] | None = None) -> str:
    return sanitize_text(prompt, redact_sensitive=redact_sensitive, excluded_log=excluded_log)
