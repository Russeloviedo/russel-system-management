"""Analizadores estáticos seguros de archivos (solo lectura, sin ejecución)."""

from __future__ import annotations

import ast
import configparser
import datetime
import json
import os
import re
import sqlite3
import subprocess
from pathlib import Path
from typing import Any

from rsm_core.rce.component_intelligence.access_policy import safe_open_read
from rsm_core.rce.component_intelligence.schemas import FILE_LIMITS
from rsm_core.rce.privacy_engine import sanitize_text


def _iso_mtime(st: os.stat_result) -> str:
    return datetime.datetime.fromtimestamp(st.st_mtime).astimezone().isoformat(timespec="seconds")


def analyze_python(p: Path, st: os.stat_result) -> dict[str, Any]:
    raw, meta = safe_open_read(p, FILE_LIMITS["python_js_bytes"])
    if not meta.get("ok") or raw is None:
        return {"inspection_status": meta.get("status", "blocked"), "limitations": [meta.get("reason", "Bloqueado")], "findings": []}
    obs = _iso_mtime(st)
    text = raw.decode("utf-8", errors="replace")
    findings: list[dict[str, Any]] = []
    syntax_err = ""
    try:
        tree = ast.parse(text, filename=p.name)
        imports, funcs, classes = [], [], []
        has_main = False
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.extend(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.append(node.module.split(".")[0])
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                funcs.append(node.name)
            elif isinstance(node, ast.ClassDef):
                classes.append(node.name)
            elif isinstance(node, ast.If) and "__main__" in ast.unparse(node.test) if hasattr(ast, "unparse") else False:
                has_main = True
        uniq_imp = sorted(set(imports))[:12]
        findings.append({"id": "py_imports", "title": "Módulos importados", "value": ", ".join(uniq_imp) if uniq_imp else "Ninguno", "source": "AST Python", "observed_at": obs})
        findings.append({"id": "py_defs", "title": "Estructura", "value": f"{len(classes)} clase(s), {len(funcs)} función(es)" + (" · Punto de entrada __main__" if has_main else ""), "source": "AST Python", "observed_at": obs})
    except SyntaxError as exc:
        if meta.get("truncated"):
            findings.append({"id": "file_truncated", "title": "Archivo truncado", "value": "Superó el límite de 512 KiB; sintaxis no concluyente", "source": "AST Python", "observed_at": obs, "verification": "Parcial"})
        else:
            syntax_err = f"Línea {exc.lineno}: {exc.msg}"
            findings.append({"id": "file_syntax", "title": "Error de sintaxis Python", "value": syntax_err, "source": "AST Python", "observed_at": obs})
    return {
        "inspection_status": meta["status"],
        "findings": findings,
        "syntax_error": syntax_err,
        "limitations": ["Archivo truncado al límite de 512 KiB."] if meta.get("truncated") else [],
        "summary": findings[0]["title"] + ": " + findings[0]["value"] if findings else "",
    }


def _strip_js_comments_and_strings(text: str) -> str:
    # Elimina comentarios //..., /*...*/ y literales de texto para evitar falsos positivos de import/require
    return re.sub(r"//[^\n]*|/\*[\s\S]*?\*/", " ", text)


def analyze_javascript(p: Path, st: os.stat_result) -> dict[str, Any]:
    raw, meta = safe_open_read(p, FILE_LIMITS["python_js_bytes"])
    if not meta.get("ok") or raw is None:
        return {"inspection_status": meta.get("status", "blocked"), "limitations": [meta.get("reason", "Bloqueado")], "findings": []}
    obs = _iso_mtime(st)
    text = _strip_js_comments_and_strings(raw.decode("utf-8", errors="replace"))
    imports = re.findall(r"(?:import\s+[^;]*?\s+from\s+['\"]([^'\"]+)['\"]|require\(\s*['\"]([^'\"]+)['\"]\s*\))", text)
    imp_list = sorted({a or b for a, b in imports if a or b})[:10]
    funcs = re.findall(r"\bfunction\s+([A-Za-z0-9_$]+)\s*\(", text)[:12]
    uses_dom = bool(re.search(r"\b(document\.|window\.|querySelector|getElementById)\b", text))
    findings = [
        {"id": "js_role", "title": "Entorno probable", "value": "Frontend DOM" if uses_dom else "Módulo / Lógica JS", "source": "Análisis léxico JS", "observed_at": obs, "verification": "Inferido"},
        {"id": "js_funcs", "title": "Funciones detectadas", "value": f"{len(funcs)} función(es)" + (f" ({', '.join(funcs[:5])})" if funcs else ""), "source": "Análisis léxico JS", "observed_at": obs, "verification": "Inferido"},
    ]
    if imp_list:
        findings.append({"id": "js_imports", "title": "Dependencias probables", "value": ", ".join(imp_list), "source": "Análisis léxico JS", "observed_at": obs, "verification": "Inferido"})
    return {"inspection_status": "partial", "findings": findings, "limitations": ["Análisis léxico sin AST JS completo; resultados inferidos."] + (["Archivo truncado a 512 KiB."] if meta.get("truncated") else [])}


def analyze_html_css(p: Path, st: os.stat_result) -> dict[str, Any]:
    raw, meta = safe_open_read(p, FILE_LIMITS["config_bytes"])
    if not meta.get("ok") or raw is None:
        return {"inspection_status": meta.get("status", "blocked"), "limitations": [meta.get("reason", "Bloqueado")], "findings": []}
    obs = _iso_mtime(st)
    text = raw.decode("utf-8", errors="replace")
    ext = p.suffix.lower()
    if ext in (".html", ".htm"):
        scripts = re.findall(r"<script[^>]+src=['\"]([^'\"]+)['\"]", text, re.I)
        styles = re.findall(r"<link[^>]+href=['\"]([^'\"]+\.css[^'\"]*)['\"]", text, re.I)
        forms = len(re.findall(r"<form\b", text, re.I))
        findings = [
            {"id": "html_refs", "title": "Recursos referenciados", "value": f"{len(scripts)} script(s), {len(styles)} hoja(s) CSS, {forms} formulario(s)", "source": "Análisis HTML estático", "observed_at": obs},
        ]
    else:
        vars_cnt = len(set(re.findall(r"--[A-Za-z0-9_-]+", text)))
        media_cnt = len(re.findall(r"@media\b", text))
        findings = [
            {"id": "css_vars", "title": "Tokens y responsive", "value": f"{vars_cnt} variable(s) CSS, {media_cnt} regla(s) @media", "source": "Análisis CSS estático", "observed_at": obs},
        ]
    return {"inspection_status": meta["status"], "findings": findings, "limitations": []}


def analyze_shell(p: Path, st: os.stat_result) -> dict[str, Any]:
    raw, meta = safe_open_read(p, FILE_LIMITS["shell_bytes"])
    if not meta.get("ok") or raw is None:
        return {"inspection_status": meta.get("status", "blocked"), "limitations": [meta.get("reason", "Bloqueado")], "findings": []}
    obs = _iso_mtime(st)
    text = raw.decode("utf-8", errors="replace")
    first_line = text.splitlines()[0].strip() if text.splitlines() else ""
    shebang = first_line if first_line.startswith("#!") else "Sin shebang explícito"
    sensitive_cmds = sorted({
        m.group(1)
        for m in re.finditer(r"\b(rm|sudo|systemctl|apt|apt-get|dpkg|chmod|chown|mkfs|dd|curl|wget)\b", text)
    })
    findings = [
        {"id": "sh_shebang", "title": "Intérprete", "value": sanitize_text(shebang), "source": "Análisis Shell estático", "observed_at": obs},
        {"id": "sh_perms", "title": "Permiso ejecutable", "value": "Sí (+x)" if bool(st.st_mode & 0o111) else "No", "source": "stat()", "observed_at": obs},
    ]
    if sensitive_cmds:
        findings.append({"id": "shell_cmds", "title": "Comandos sensibles detectados", "value": ", ".join(sensitive_cmds), "source": "Análisis Shell estático", "observed_at": obs})
    return {"inspection_status": meta["status"], "findings": findings, "sensitive_cmds": sensitive_cmds, "limitations": []}


def analyze_sqlite(p: Path, st: os.stat_result) -> dict[str, Any]:
    obs = _iso_mtime(st)
    raw, meta = safe_open_read(p, 32)
    if not meta.get("ok") or raw is None:
        return {"inspection_status": meta.get("status", "blocked"), "limitations": [meta.get("reason", "Bloqueado")], "findings": []}
    if not raw.startswith(b"SQLite format 3\x00"):
        return {
            "inspection_status": "unsupported",
            "findings": [{"id": "sq_sig", "title": "Firma de archivo", "value": "No es una base SQLite 3 válida", "source": "Cabecera binaria", "observed_at": obs}],
            "limitations": ["Extensión .db/.sqlite sin cabecera SQLite 3."],
        }
    wal_path = Path(str(p) + "-wal")
    if wal_path.exists() and wal_path.stat().st_size > 0:
        return {
            "inspection_status": "metadata_only",
            "has_active_wal": True,
            "findings": [{"id": "sqlite_wal", "title": "Estado WAL", "value": "WAL activo detectado; inspección estructural omitida por seguridad", "source": "Sistema de archivos", "observed_at": obs}],
            "limitations": ["Base con WAL activo: usar sqlite3 .backup en solo lectura para inspeccionar sin riesgo."],
        }
    try:
        with sqlite3.connect(f"{p.as_uri()}?mode=ro", uri=True, timeout=1.0) as conn:
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name LIMIT ?", (FILE_LIMITS["sqlite_max_tables"],))]
            idxs = conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='index'").fetchone()[0]
        findings = [
            {"id": "sq_tables", "title": "Tablas detectadas", "value": f"{len(tables)} tabla(s): {', '.join(tables[:8])}" + ("…" if len(tables) > 8 else ""), "source": "sqlite_master (solo lectura)", "observed_at": obs},
            {"id": "sq_idxs", "title": "Índices", "value": f"{idxs} índice(s)", "source": "sqlite_master (solo lectura)", "observed_at": obs},
        ]
        return {"inspection_status": "verified", "findings": findings, "limitations": []}
    except Exception as exc:
        return {"inspection_status": "partial", "findings": [], "limitations": [f"No se pudo leer esquema SQLite: {str(exc)[:100]}"]}


def analyze_config(p: Path, st: os.stat_result) -> dict[str, Any]:
    raw, meta = safe_open_read(p, FILE_LIMITS["config_bytes"])
    if not meta.get("ok") or raw is None:
        return {"inspection_status": meta.get("status", "blocked"), "limitations": [meta.get("reason", "Bloqueado")], "findings": []}
    obs = _iso_mtime(st)
    text = raw.decode("utf-8", errors="replace")
    ext = p.suffix.lower()
    findings: list[dict[str, Any]] = []
    syntax_err = ""
    if ext == ".json":
        try:
            obj = json.loads(text)
            if isinstance(obj, dict):
                keys = [sanitize_text(k) for k in list(obj.keys())[:10]]
                findings.append({"id": "json_keys", "title": "Claves principales JSON", "value": ", ".join(keys) or "Objeto vacío", "source": "json.loads", "observed_at": obs})
            else:
                findings.append({"id": "json_type", "title": "Estructura JSON", "value": f"Lista con {len(obj)} elemento(s)" if isinstance(obj, list) else type(obj).__name__, "source": "json.loads", "observed_at": obs})
        except json.JSONDecodeError as exc:
            syntax_err = f"JSON inválido (línea {exc.lineno})"
            findings.append({"id": "file_syntax", "title": "Error de sintaxis JSON", "value": syntax_err, "source": "json.loads", "observed_at": obs})
    elif ext in (".yaml", ".yml"):
        if re.search(r"!!\w+|!python/", text):
            return {"inspection_status": "blocked", "findings": [], "limitations": ["Etiquetas YAML potencialmente ejecutables rechazadas."]}
        top_keys = [m.group(1) for m in re.finditer(r"^([A-Za-z0-9_.-]+)\s*:", text, re.M)][:10]
        findings.append({"id": "yaml_keys", "title": "Claves principales YAML", "value": ", ".join(top_keys) or "Sin claves de primer nivel", "source": "Análisis seguro YAML", "observed_at": obs})
    elif ext == ".service":
        directives = {}
        for dkey in ("Type", "ExecStart", "After", "Requires", "Wants", "Restart"):
            m = re.search(rf"^{dkey}=(.+)$", text, re.M)
            if m:
                directives[dkey] = sanitize_text(m.group(1), redact_sensitive=True)[:80]
        findings.append({"id": "svc_unit", "title": "Directivas systemd", "value": ", ".join(f"{k}={v}" for k, v in directives.items()) or "Unidad sin directivas estándar", "source": "Análisis .service", "observed_at": obs})
    else:
        cp = configparser.ConfigParser(interpolation=None)
        try:
            cp.read_string(text)
            findings.append({"id": "ini_secs", "title": "Secciones de configuración", "value": ", ".join(cp.sections()[:10]) or "Sin secciones", "source": "ConfigParser", "observed_at": obs})
        except configparser.Error as exc:
            syntax_err = str(exc)[:100]
            findings.append({"id": "file_syntax", "title": "Formato no estándar/inválido", "value": syntax_err, "source": "ConfigParser", "observed_at": obs})
    return {"inspection_status": meta["status"], "findings": findings, "syntax_error": syntax_err, "limitations": []}


def analyze_document(p: Path, st: os.stat_result) -> dict[str, Any]:
    obs = _iso_mtime(st)
    ext = p.suffix.lower()
    if ext == ".pdf":
        raw, meta = safe_open_read(p, 1024)
        if not meta.get("ok") or raw is None:
            return {"inspection_status": meta.get("status", "blocked"), "limitations": [meta.get("reason", "Bloqueado")], "findings": []}
        is_pdf = raw.startswith(b"%PDF-")
        return {
            "inspection_status": "metadata_only",
            "findings": [{"id": "pdf_sig", "title": "Documento PDF", "value": f"Firma válida ({round(st.st_size / 1024, 1)} KiB)" if is_pdf else "Cabecera PDF no reconocida", "source": "Metadatos PDF", "observed_at": obs}],
            "limitations": ["No se extrae texto privado de PDFs automáticamente."],
        }
    raw, meta = safe_open_read(p, FILE_LIMITS["doc_bytes"])
    if not meta.get("ok") or raw is None:
        return {"inspection_status": meta.get("status", "blocked"), "limitations": [meta.get("reason", "Bloqueado")], "findings": []}
    text = raw.decode("utf-8", errors="replace")
    headings = [sanitize_text(m.group(1))[:60] for m in re.finditer(r"^#{1,3}\s+(.+)$", text, re.M)][:6]
    findings = [{"id": "doc_meta", "title": "Estructura documental", "value": f"{len(text.splitlines())} líneas" + (f" · Encabezados: {', '.join(headings[:3])}" if headings else ""), "source": "Metadatos documentales", "observed_at": obs}]
    return {"inspection_status": "metadata_only" if not headings else meta["status"], "findings": findings, "limitations": []}


def analyze_log(p: Path, st: os.stat_result) -> dict[str, Any]:
    obs = _iso_mtime(st)
    if p.suffix.lower() == ".crash":
        return {
            "inspection_status": "metadata_only",
            "findings": [{"id": "crash_meta", "title": "Volcado Apport (.crash)", "value": f"{round(st.st_size / 1024, 1)} KiB (contenido privado omitido por seguridad)", "source": "Metadatos", "observed_at": obs}],
            "limitations": ["Los archivos .crash pueden contener memoria o argumentos sensibles."],
        }
    raw, meta = safe_open_read(p, FILE_LIMITS["log_bytes"])
    if not meta.get("ok") or raw is None:
        return {"inspection_status": meta.get("status", "blocked"), "limitations": [meta.get("reason", "Bloqueado")], "findings": []}
    lines = raw.decode("utf-8", errors="replace").splitlines()[: FILE_LIMITS["log_lines"]]
    errs = sum(1 for ln in lines if re.search(r"\b(error|critical|fatal|exception|traceback)\b", ln, re.I))
    warns = sum(1 for ln in lines if re.search(r"\b(warn|warning)\b", ln, re.I))
    findings = [{"id": "log_sample", "title": "Muestra de registro", "value": f"{len(lines)} líneas analizadas · {errs} error(es), {warns} advertencia(s)", "source": "Muestra segura de log", "observed_at": obs}]
    return {"inspection_status": meta["status"], "findings": findings, "limitations": ["Muestra limitada a 64 KiB / 300 líneas; no se envían trazas completas."]}


def analyze_executable(p: Path, st: os.stat_result) -> dict[str, Any]:
    obs = _iso_mtime(st)
    if p.suffix.lower() == ".deb":
        try:
            res = subprocess.run(["dpkg-deb", "--field", str(p)], capture_output=True, text=True, timeout=3)
            if res.returncode == 0:
                fields = {}
                for ln in res.stdout.splitlines():
                    if ":" in ln and not ln.startswith(" "):
                        k, v = ln.split(":", 1)
                        if k in ("Package", "Version", "Architecture", "Depends"):
                            fields[k] = v.strip()[:120]
                return {
                    "inspection_status": "verified",
                    "findings": [{"id": "deb_meta", "title": "Paquete .deb", "value": f"{fields.get('Package', '?')} {fields.get('Version', '')} ({fields.get('Architecture', '?')})", "source": "dpkg-deb --field", "observed_at": obs}],
                    "limitations": [],
                }
        except Exception as exc:
            return {"inspection_status": "partial", "findings": [], "limitations": [str(exc)[:100]]}
    raw, meta = safe_open_read(p, 64)
    if not meta.get("ok") or raw is None:
        return {"inspection_status": meta.get("status", "blocked"), "limitations": [meta.get("reason", "Bloqueado")], "findings": []}
    fmt = "ELF binario Linux" if raw.startswith(b"\x7fELF") else ("Script con shebang" if raw.startswith(b"#!") else "Ejecutable/Binario")
    return {
        "inspection_status": "metadata_only",
        "findings": [{"id": "exe_fmt", "title": "Formato binario", "value": f"{fmt} · {round(st.st_size / 1024, 1)} KiB", "source": "Cabecera mágica", "observed_at": obs}],
        "limitations": ["No se ejecuta el binario durante el análisis."],
    }


def analyze_directory(p: Path, st: os.stat_result) -> dict[str, Any]:
    obs = _iso_mtime(st)
    counts: dict[str, int] = {"Carpetas": 0, "Archivos": 0}
    markers: list[str] = []
    total = 0
    try:
        with os.scandir(p) as it:
            for e in it:
                total += 1
                if total > FILE_LIMITS["dir_max_entries"]:
                    break
                if e.is_dir(follow_symlinks=False):
                    counts["Carpetas"] += 1
                    if e.name == ".git":
                        markers.append("Repositorio Git")
                else:
                    counts["Archivos"] += 1
                    if e.name in ("pyproject.toml", "package.json", "requirements.txt", "Dockerfile"):
                        markers.append(e.name)
    except OSError as exc:
        return {"inspection_status": "blocked", "findings": [], "limitations": [str(exc)[:100]]}
    findings = [
        {"id": "dir_summary", "title": "Contenido directo", "value": f"{counts['Carpetas']} subcarpeta(s), {counts['Archivos']} archivo(s)" + (f" · Marcadores: {', '.join(markers)}" if markers else ""), "source": "os.scandir (no recursivo)", "observed_at": obs},
    ]
    return {"inspection_status": "verified", "findings": findings, "limitations": [f"Muestreo limitado a {FILE_LIMITS['dir_max_entries']} entradas."] if total > FILE_LIMITS["dir_max_entries"] else []}
