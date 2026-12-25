"""Política centralizada de acceso seguro a rutas y archivos (O_NOFOLLOW + fstat, sin symlinks/secretos)."""

from __future__ import annotations

import os
import stat
from pathlib import Path
from typing import Any

from rsm_core.store import HOME

_BLOCKED_SEGMENTS = {
    ".ssh",
    ".gnupg",
    ".aws",
    ".pki",
    ".password-store",
    "keyrings",
    ".mozilla",
    ".config/google-chrome",
    ".config/chromium",
}

_BLOCKED_NAMES = {
    ".env",
    ".netrc",
    ".npmrc",
    "ai_keys.json",
    "id_rsa",
    "id_ed25519",
    "id_ecdsa",
    "cookies",
    "cookies.sqlite",
    "login data",
    "shadow",
    "gshadow",
    "credentials.json",
    "auth.json",
}

_BLOCKED_PREFIXES = ("/proc", "/sys", "/dev", "/run", "/root", "/boot", "/lost+found")


def is_sensitive_path(path: Path) -> tuple[bool, str]:
    p_str = str(path)
    if p_str == "/etc/shadow" or p_str == "/etc/gshadow":
        return True, "Archivo de credenciales del sistema bloqueado"
    for pref in _BLOCKED_PREFIXES:
        if p_str == pref or p_str.startswith(pref + "/"):
            return True, f"Ruta protegida del sistema ({pref})"
    low_parts = [part.lower() for part in path.parts]
    for seg in _BLOCKED_SEGMENTS:
        if seg in low_parts or seg in p_str.lower():
            return True, f"Directorio sensible bloqueado ({seg})"
    name_low = path.name.lower()
    if (
        name_low in _BLOCKED_NAMES
        or name_low.startswith(".env.")
        or name_low.endswith((".key", ".pem", ".p12", ".pfx", ".kdbx", ".coredump"))
    ):
        return True, f"Archivo sensible o de credenciales bloqueado ({path.name})"
    return False, ""


def validate_safe_path(raw_path: str | Path, allow_dir: bool = False) -> dict[str, Any]:
    """Valida ruta sin seguir symlinks, bloquea hardlinks/especiales y devuelve estado seguro."""
    if not raw_path:
        return {"ok": False, "status": "unavailable", "reason": "Ruta vacía"}
    p = Path(raw_path)
    if not p.is_absolute():
        return {"ok": False, "status": "blocked", "reason": "Se requiere ruta absoluta"}
    if ".." in p.parts:
        return {"ok": False, "status": "blocked", "reason": "Segmento '..' no permitido"}

    blocked, reason = is_sensitive_path(p)
    if blocked:
        return {"ok": False, "status": "blocked", "reason": reason}

    # Verificar ancestros contra symlinks
    cur = p
    while cur != cur.parent:
        try:
            if cur.is_symlink():
                return {"ok": False, "status": "blocked", "reason": f"Enlace simbólico bloqueado: {cur.name}"}
        except OSError:
            return {"ok": False, "status": "blocked", "reason": "No se pudo verificar la ruta padre"}
        cur = cur.parent

    try:
        st = p.lstat()
    except FileNotFoundError:
        return {"ok": False, "status": "unavailable", "reason": "Archivo no encontrado"}
    except PermissionError:
        return {"ok": False, "status": "blocked", "reason": "Permisos insuficientes"}
    except OSError as exc:
        return {"ok": False, "status": "unavailable", "reason": str(exc)[:120]}

    if stat.S_ISLNK(st.st_mode):
        return {"ok": False, "status": "blocked", "reason": "Enlace simbólico rechazado por política de seguridad"}
    if stat.S_ISFIFO(st.st_mode) or stat.S_ISSOCK(st.st_mode) or stat.S_ISCHR(st.st_mode) or stat.S_ISBLK(st.st_mode):
        return {"ok": False, "status": "blocked", "reason": "Archivo especial/dispositivo/FIFO/socket rechazado"}
    if stat.S_ISDIR(st.st_mode):
        if not allow_dir:
            return {"ok": False, "status": "blocked", "reason": "Es un directorio"}
        return {"ok": True, "status": "verified", "path": p, "stat": st, "is_dir": True}
    if not stat.S_ISREG(st.st_mode):
        return {"ok": False, "status": "blocked", "reason": "No es archivo regular"}
    if st.st_nlink > 1:
        return {"ok": False, "status": "blocked", "reason": "Enlace duro (hardlink) rechazado por política conservadora"}

    return {"ok": True, "status": "verified", "path": p, "stat": st, "is_dir": False}


def safe_open_read(p: Path, max_bytes: int) -> tuple[bytes | None, dict[str, Any]]:
    """Abre con O_NOFOLLOW y valida fstat() para evitar condiciones de carrera TOCTOU."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(str(p), flags)
    except OSError as exc:
        return None, {"ok": False, "status": "blocked", "reason": f"Apertura segura rechazada: {exc}"}
    try:
        fst = os.fstat(fd)
        if not stat.S_ISREG(fst.st_mode):
            return None, {"ok": False, "status": "blocked", "reason": "El descriptor no corresponde a archivo regular"}
        if fst.st_nlink > 1:
            return None, {"ok": False, "status": "blocked", "reason": "Enlace duro rechazado en fstat"}
        if fst.st_size > max_bytes:
            data = os.read(fd, max_bytes)
            return data, {"ok": True, "status": "partial", "truncated": True, "size": fst.st_size, "mtime": fst.st_mtime}
        data = os.read(fd, max_bytes + 1)
        return data[:max_bytes], {"ok": True, "status": "verified", "truncated": len(data) > max_bytes, "size": fst.st_size, "mtime": fst.st_mtime}
    finally:
        os.close(fd)
