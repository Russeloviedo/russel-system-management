"""Orquestador de Component Intelligence Engine (CIE) integrado con RCE 2.0."""

from __future__ import annotations

from typing import Any

from rsm_core.rce.component_intelligence.adaptive_questions import generate_adaptive_questions
from rsm_core.rce.component_intelligence.profile_registry import PROFILES, select_profile_id
from rsm_core.rce.component_intelligence.relevance_engine import build_relevance_block
from rsm_core.rce.component_intelligence.schemas import CIE_SCHEMA_VERSION
from rsm_core.rce.question_engine import resolve_dynamic_variables
from rsm_core.store import get, now


def build_component_intelligence(
    c,
    component_id: str,
    label: str,
    cls: dict[str, Any],
    meta: dict[str, Any],
    n: dict[str, Any] | None,
    evidences: list[dict[str, Any]],
    file_inspection: dict[str, Any] | None = None,
) -> dict[str, Any]:
    profile_id = select_profile_id(cls, meta, n)
    profile = PROFILES.get(profile_id, PROFILES["provisional_unknown"])

    # 5 preguntas base especializadas del perfil con contrato de evidencias
    base_questions: list[dict[str, Any]] = []
    for qid, purpose, tmpl, req_evs, opt_evs in profile["questions"][:5]:
        rendered = resolve_dynamic_variables(tmpl, cls, evidences, label, n)
        base_questions.append({
            "id": qid,
            "text": rendered,
            "purpose": purpose,
            "priority": 86 - len(base_questions) * 2,
            "required_collectors": list(profile["collectors"]),
            "required_evidences": list(req_evs),
            "optional_evidences": list(opt_evs),
            "adaptive": False,
            "custom": False,
            "suggested_depth": "avanzado",
        })

    # Hasta 3 preguntas adaptativas basadas en condiciones reales
    adaptive_qs = generate_adaptive_questions(label, evidences, file_inspection=file_inspection)

    # Preguntas personalizadas del usuario
    cat, sub = cls.get("category", ""), cls.get("subcategory", "")
    custom_qs: list[dict[str, Any]] = []
    for idx, entry in enumerate(get(c, "custom_ai_questions", []) or []):
        if not isinstance(entry, dict) or not str(entry.get("text") or "").strip():
            continue
        scope = str(entry.get("scope") or "all")
        match = (
            scope == "all"
            or (scope == "item" and n is not None)
            or (scope == "area" and n is None)
            or scope == f"category:{cat}"
            or scope == f"subcategory:{sub}"
            or (n and scope == f"node:{n['id']}")
            or (cat == "Proyectos" and scope == f"project:{label}")
            or (cat == "Archivos" and scope == f"filetype:{sub}")
        )
        if match:
            custom_qs.append({
                "id": f"custom-{idx}",
                "text": resolve_dynamic_variables(str(entry["text"]).strip(), cls, evidences, label, n),
                "purpose": "Personalizada",
                "priority": 79,
                "adaptive": False,
                "custom": True,
                "custom_index": idx,
                "suggested_depth": "avanzado",
            })

    all_questions = adaptive_qs + base_questions + custom_qs
    all_questions.sort(key=lambda x: (-x["priority"], x["text"]))

    relevance = build_relevance_block(
        component_id=component_id,
        profile_id=profile_id,
        cls=cls,
        evidences=evidences,
        file_inspection=file_inspection,
    )

    insp_status = "verified"
    if file_inspection and file_inspection.get("inspection_status"):
        insp_status = file_inspection["inspection_status"]
    elif cls.get("provisional"):
        insp_status = "partial"

    return {
        "schema_version": CIE_SCHEMA_VERSION,
        "component_intelligence": {
            "component_id": component_id,
            "category": cat,
            "subcategory": sub,
            "profile": profile_id,
            "inspection_status": insp_status,
            "relevance": {
                "visible": relevance["visible"],
                "title": relevance["title"],
                "summary": relevance["summary"],
                "confidence": relevance["confidence"],
                "evidence_ids": relevance["evidence_ids"],
            },
            "findings": relevance["findings"],
            "questions": all_questions,
            "limitations": file_inspection.get("limitations", []) if file_inspection else [],
            "generated_at": now(),
        },
        "questions": all_questions,
    }
