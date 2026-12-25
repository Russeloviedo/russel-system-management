"""Inspector seguro de archivos y directorios para CIE/RCE (solo lectura)."""

from __future__ import annotations

from typing import Any

from rsm_core.rce.collectors.files.analyzers import (
    analyze_config,
    analyze_directory,
    analyze_document,
    analyze_executable,
    analyze_html_css,
    analyze_javascript,
    analyze_log,
    analyze_python,
    analyze_shell,
    analyze_sqlite,
)
from rsm_core.rce.component_intelligence.access_policy import validate_safe_path


def is_authorized_structural(p: Path, authorized_roots: list[Path] | None = None) -> bool:
    from rsm_core.store import ROOT
    roots = [ROOT.resolve()] + [r.resolve() for r in (authorized_roots or []) if r]
    try:
        pr = p.resolve()
        return any(pr.is_relative_to(rt) for rt in roots)
    except OSError:
        return False


def inspect_file(path_str: str, authorized_roots: list[Path] | None = None, allow_content: bool = False) -> dict[str, Any]:
    chk = validate_safe_path(path_str, allow_dir=True)
    if not chk.get("ok"):
        return {
            "inspection_status": chk.get("status", "blocked"),
            "findings": [],
            "limitations": [chk.get("reason", "Acceso no autorizado")],
        }
    p = chk["path"]
    st = chk["stat"]
    if chk.get("is_dir"):
        return analyze_directory(p, st)

    ext = p.suffix.lower()
    # Política Nivel 1 (Metadatos por defecto) para documentos personales o rutas fuera de proyectos autorizados
    is_auth = allow_content or is_authorized_structural(p, authorized_roots)
    if ext in (".md", ".txt", ".pdf") and not is_auth:
        return {
            "inspection_status": "metadata_only",
            "findings": [{"id": "doc_meta_only", "title": "Metadatos del documento", "value": f"{round(st.st_size / 1024, 1)} KiB · Tipo {ext}", "source": "stat() (Nivel 1: solo metadatos)"}],
            "limitations": ["Documento fuera de proyecto autorizado: contenido y encabezados omitidos por política de privacidad."],
        }

    if ext == ".py" and is_auth:
        return analyze_python(p, st)
    if ext in (".js", ".mjs", ".ts") and is_auth:
        return analyze_javascript(p, st)
    if ext in (".html", ".htm", ".css") and is_auth:
        return analyze_html_css(p, st)
    if ext in (".sh", ".bash") and is_auth:
        return analyze_shell(p, st)
    if ext in (".sqlite", ".sqlite3", ".db") and is_auth:
        return analyze_sqlite(p, st)
    if ext in (".json", ".yaml", ".yml", ".toml", ".conf", ".ini", ".service") and is_auth:
        return analyze_config(p, st)
    if ext in (".md", ".txt", ".pdf"):
        return analyze_document(p, st)
    if ext in (".log", ".crash") and is_auth:
        return analyze_log(p, st)
    if ext == ".deb" or bool(st.st_mode & 0o111):
        return analyze_executable(p, st)

    return {
        "inspection_status": "metadata_only",
        "findings": [{"id": "file_gen", "title": "Tamaño y permisos", "value": f"{round(st.st_size / 1024, 1)} KiB · Modo {oct(st.st_mode & 0o777)}", "source": "stat()"}],
        "limitations": ["Extensión sin analizador estructural autorizado; solo metadatos."],
    }
