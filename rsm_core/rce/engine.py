"""Orquestador principal de Russel Context Engine 2.0 (RCE 2.0)."""

from __future__ import annotations

import hashlib
import os
import time
from pathlib import Path
from typing import Any

from rsm_core.rce.classifier import classify_component, resolve_target
from rsm_core.rce.collectors.artificial_intelligence import collect_ai
from rsm_core.rce.collectors.domain import (
    collect_applications_services,
    collect_containers,
    collect_files,
    collect_incidents,
    collect_networks,
    collect_operating_system,
    collect_projects,
    collect_security,
)
from rsm_core.rce.collectors.files.inspector import inspect_file
from rsm_core.rce.collectors.hardware import collect_hardware, collect_performance
from rsm_core.rce.collectors.storage import collect_storage
from rsm_core.rce.component_intelligence.engine import build_component_intelligence
from rsm_core.rce.context_optimizer import optimize_evidences
from rsm_core.rce.evidence_validator import detect_contradictions, make_evidence, summarize_validation
from rsm_core.rce.intent_engine import detect_intents
from rsm_core.rce.privacy_engine import sanitize_recursive
from rsm_core.rce.prompt_builder import build_structured_prompt
from rsm_core.rce.provider_adapter import adapt_for_provider
from rsm_core.store import now

# Caché breve de solo lectura para evitar recolecciones repetidas al mover el cursor (TTL = 10 s)
_CTX_CACHE: dict[tuple[str, str, str, bool], tuple[float, dict[str, Any]]] = {}
_CACHE_TTL_S = 10.0


def _file_signature(path_str: str) -> str:
    if not path_str:
        return ""
    try:
        st = Path(path_str).lstat()
        return f"{st.st_dev}:{st.st_ino}:{st.st_size}:{st.st_mtime_ns}:{st.st_mode}"
    except OSError:
        return "missing"


def _demo_evidences(c, n: dict[str, Any] | None, col_name: str) -> list[dict[str, Any]]:
    """Recolector sintético aislado para Modo Demo (nunca lee psutil, sysfs ni archivos personales)."""
    if col_name == "hardware":
        return [
            make_evidence("hw_cpu_model", "Procesador (Demo)", "CPU Demo 8-Core", "Modo Demo", verificacion="Estimado"),
            make_evidence("hw_gpu_model", "GPU (Demo)", "GPU Demo 8 GiB", "Modo Demo", verificacion="Estimado"),
            make_evidence("ram_total", "RAM total (Demo)", 16.0, "Modo Demo", unidad="GiB", verificacion="Estimado"),
            make_evidence("ram_avail", "RAM disponible (Demo)", 10.5, "Modo Demo", unidad="GiB", verificacion="Estimado"),
        ]
    if col_name == "performance":
        return [
            make_evidence("perf_CPU", "CPU (Demo)", 18.0, "Modo Demo", unidad="%", verificacion="Estimado"),
            make_evidence("perf_RAM", "RAM (Demo)", 34.0, "Modo Demo", unidad="%", verificacion="Estimado"),
        ]
    if col_name == "artificial_intelligence":
        from rsm_core.rce.collectors.artificial_intelligence import collect_ai
        return collect_ai(c, n)
    return []


def collect_context(
    c,
    target: dict[str, Any] | str,
    depth: str = "avanzado",
    question: str = "",
    redact_sensitive: bool = False,
    provider: str = "ollama",
    enabled_groups: list[str] | None = None,
    question_id: str = "",
    demo: bool = False,
) -> dict[str, Any]:
    depth = depth if depth in ("basico", "avanzado", "completo") else "avanzado"
    demo_mode = bool(demo or os.environ.get("RSM_DEMO") == "1")
    prov_info = adapt_for_provider(provider)
    if prov_info["is_external"]:
        redact_sensitive = True

    n, meta = resolve_target(c, target)
    cls = classify_component(c, target)
    nid = str(meta.get("id") or meta.get("node") or (n["id"] if n else "")).strip()
    label = str((n or {}).get("name") or meta.get("label") or nid or "Elemento")
    intent_info = detect_intents(question, category=cls["category"])

    from rsm_core import store as _store
    from rsm_core.rce.component_intelligence.profile_registry import PROFILES, select_profile_id
    try:
        db_sig = f"{_store.DB}:{_store.DB.stat().st_mtime_ns}"
    except OSError:
        db_sig = str(_store.DB)
    p_raw_sig = str(meta.get("path") or (n.get("path") if n else "") or "")
    q_hash = hashlib.sha256(question.strip().encode("utf-8")).hexdigest()[:24]
    grp_sig = tuple(sorted(enabled_groups)) if enabled_groups is not None else None
    cache_key = (
        db_sig,
        nid or label,
        q_hash,
        question_id,
        depth,
        prov_info["provider"],
        bool(redact_sensitive),
        grp_sig,
        demo_mode,
        _file_signature(p_raw_sig),
    )
    if cache_key in _CTX_CACHE:
        ts_saved, cached_val = _CTX_CACHE[cache_key]
        if (time.monotonic() - ts_saved) <= _CACHE_TTL_S:
            return cached_val
    if len(_CTX_CACHE) > 200:
        _CTX_CACHE.clear()

    evidences: list[dict[str, Any]] = [
        make_evidence("id", "Identificador", nid or "Sección", "RSM SQLite"),
        make_evidence("name", "Nombre", label, "RSM SQLite"),
        make_evidence("category", "Categoría semántica", cls["category"], "RCE Clasificador", verificacion="Inferido" if cls["provisional"] else "Observado directamente"),
        make_evidence("subcategory", "Subcategoría", cls["subcategory"], "RCE Clasificador", verificacion="Inferido" if cls["provisional"] else "Observado directamente"),
    ]
    if n and n.get("why"):
        evidences.append(make_evidence("why", "Función anotada", n.get("why"), "Nota manual", verificacion="Registrado manualmente"))

    selected_collectors = list(intent_info["collectors"])
    req_evidences: list[str] = []
    if question_id:
        prof_id = select_profile_id(cls, meta, n)
        prof_obj = PROFILES.get(prof_id) or {}
        for pq_id, _p, _t, req_e, _opt_e in prof_obj.get("questions", []):
            if pq_id == question_id:
                req_evidences = list(req_e)
                for rc in prof_obj.get("collectors", []):
                    if rc not in selected_collectors:
                        selected_collectors.append(rc)
                break
    if depth == "basico":
        selected_collectors = [x for x in selected_collectors if x in ("hardware", "artificial_intelligence", "storage", "networks", "projects", "files", "containers")][:1]
    elif depth == "completo":
        # En completo incluimos también incidentes, seguridad y rendimiento además de los de intención
        for extra in ("incidents", "security", "performance"):
            if extra not in selected_collectors:
                selected_collectors.append(extra)

    if enabled_groups is not None:
        selected_collectors = [g for g in selected_collectors if g in enabled_groups]

    auth_roots = []
    if os.environ.get("RSM_ALLOW_PROJECT_INSPECT") == "1":
        try:
            auth_roots = [Path(r["path"]) for r in c.execute("SELECT json_extract(auto,'$.path') AS path FROM nodes WHERE kind='Proyecto'").fetchall() if r["path"]]
        except Exception:
            pass

    collector_map = {
        "hardware": lambda: collect_hardware(c, n),
        "performance": lambda: collect_performance(c, n),
        "storage": lambda: collect_storage(c, n),
        "artificial_intelligence": lambda: collect_ai(c, n),
        "networks": lambda: collect_networks(c, n),
        "security": lambda: collect_security(c, n),
        "applications": lambda: collect_applications_services(c, n),
        "services": lambda: collect_applications_services(c, n),
        "projects": lambda: collect_projects(c, n),
        "files": lambda: collect_files(c, n, path_str=str(meta.get("path") or "")),
        "containers": lambda: collect_containers(c, n),
        "operating_system": lambda: collect_operating_system(c, n),
        "incidents": lambda: collect_incidents(c, n, category=cls["category"]),
    }

    file_inspection: dict[str, Any] | None = None
    used_collectors: list[str] = []
    for col_name in selected_collectors:
        if demo_mode:
            used_collectors.append(col_name)
            evidences.extend(_demo_evidences(c, n, col_name))
            continue
        fn = collector_map.get(col_name)
        if fn:
            used_collectors.append(col_name)
            evidences.extend(fn())
            if col_name == "files":
                p_raw = str(meta.get("path") or (n.get("path") if n else "") or "")
                if p_raw:
                    file_inspection = inspect_file(p_raw, authorized_roots=auth_roots)
                    for f in file_inspection.get("findings", []):
                        evidences.append(
                            make_evidence(
                                f.get("id", "file_finding"),
                                f["title"],
                                f["value"],
                                f.get("source", "Inspector de archivos"),
                                fecha_observacion=f.get("observed_at", ""),
                                verificacion=f.get("verification", "Observado directamente"),
                                confianza=f.get("confidence", "Alta"),
                                limitaciones=f.get("limitations", []),
                            )
                        )

    evidences = detect_contradictions(evidences)
    evidences, opt_warnings = optimize_evidences(evidences, max_items=prov_info["max_context_items"])

    excluded_log: list[str] = []
    evidences = sanitize_recursive(evidences, redact_sensitive=redact_sensitive, excluded_log=excluded_log)
    if file_inspection:
        file_inspection = sanitize_recursive(file_inspection, redact_sensitive=redact_sensitive, excluded_log=excluded_log)
    clean_label = sanitize_recursive(label, redact_sensitive=redact_sensitive, excluded_log=excluded_log)
    validation = summarize_validation(evidences)

    if req_evidences:
        present_ids = {e["id"] for e in evidences if e.get("verificacion") != "No disponible"}
        missing_req = [rid for rid in req_evidences if rid not in present_ids]
        if missing_req:
            validation["faltantes"] = list(dict.fromkeys(list(validation.get("faltantes", [])) + missing_req))

    result = {
        "engine_version": "2.0.0",
        "demo": demo_mode,
        "classification": cls,
        "label": clean_label,
        "depth": depth,
        "intent": intent_info,
        "collectors_used": used_collectors,
        "evidences": evidences,
        "file_inspection": file_inspection,
        "validation": validation,
        "limitations": opt_warnings + (file_inspection.get("limitations", []) if file_inspection else []),
        "redact_sensitive": redact_sensitive,
        "excluded_sensitive": excluded_log,
        "provider": prov_info,
        "generated_at": now(),
    }
    if enabled_groups is None:
        _CTX_CACHE[cache_key] = (time.monotonic(), result)
    return result


def generate_questions(c, target: dict[str, Any] | str, depth: str = "avanzado", provider: str = "ollama", demo: bool = False) -> dict[str, Any]:
    n, meta = resolve_target(c, target)
    ctx_depth = "basico" if depth == "basico" else "completo"
    ctx = collect_context(c, target, depth=ctx_depth, question="diagnóstico rendimiento seguridad compatibilidad" if ctx_depth == "completo" else "", provider=provider, demo=demo)
    cie = build_component_intelligence(
        c,
        component_id=str(meta.get("id") or meta.get("node") or (n["id"] if n else "") or ctx["label"]),
        label=ctx["label"],
        cls=ctx["classification"],
        meta=meta,
        n=n,
        evidences=ctx["evidences"],
        file_inspection=ctx.get("file_inspection"),
    )
    grouped: dict[str, list[dict[str, Any]]] = {}
    for q in cie["questions"]:
        grouped.setdefault(q["purpose"], []).append(q)

    return {
        "engine_version": "2.0.0",
        "schema_version": cie["schema_version"],
        "component_intelligence": cie["component_intelligence"],
        "classification": ctx["classification"],
        "label": ctx["label"],
        "questions": cie["questions"],
        "by_purpose": grouped,
        "context_preview": ctx,
    }


def build_prompt(
    c,
    target: dict[str, Any] | str,
    question: str,
    depth: str = "avanzado",
    redact_sensitive: bool = False,
    provider: str = "ollama",
    enabled_groups: list[str] | None = None,
    question_id: str = "",
    demo: bool = False,
) -> dict[str, Any]:
    ctx = collect_context(
        c,
        target,
        depth=depth,
        question=question,
        redact_sensitive=redact_sensitive,
        provider=provider,
        enabled_groups=enabled_groups,
        question_id=question_id,
        demo=demo,
    )
    return build_structured_prompt(ctx, question=question, redact_sensitive=ctx["redact_sensitive"])
