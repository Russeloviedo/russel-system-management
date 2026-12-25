"""Generador de preguntas adaptativas con referencia explícita a evidencias (CIE)."""

from __future__ import annotations

from typing import Any

from rsm_core.rce.component_intelligence.schemas import FILE_LIMITS


def generate_adaptive_questions(
    label: str,
    evidences: list[dict[str, Any]],
    file_inspection: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []

    def add(qid: str, purpose: str, text: str, trigger_ids: list[str], reason: str):
        if len(out) >= FILE_LIMITS["max_adaptive_questions"]:
            return
        out.append({
            "id": qid,
            "purpose": purpose,
            "text": text,
            "priority": 98 - len(out) * 2,
            "adaptive": True,
            "adaptive_reason": reason,
            "trigger_evidences": trigger_ids,
            "suggested_depth": "completo",
            "custom": False,
        })

    # 1. Incidentes activos reales (excluyendo inc_none)
    active_incs = [
        e for e in evidences
        if e["id"].startswith("inc_") and e["id"] != "inc_none" and e["verificacion"] == "Observado directamente"
    ]
    if active_incs:
        add(
            "adapt_active_inc",
            "Diagnóstico",
            f"Se detectaron {len(active_incs)} incidente(s) activo(s) en «{label}». ¿Cuál es la causa probable y qué comprobación segura recomiendas?",
            [e["id"] for e in active_incs[:2]],
            f"Evidencia: {active_incs[0]['valor']}",
        )

    # 2. Uso elevado de RAM
    ram_pct = next((float(e["valor"]) for e in evidences if e["id"] in ("ram_used_pct", "perf_RAM") and isinstance(e["valor"], (int, float))), 0.0)
    if ram_pct >= 80.0:
        add(
            "adapt_high_ram",
            "Rendimiento",
            f"La memoria RAM está al {ram_pct}%. ¿Qué procesos ligados a «{label}» consumen más memoria?",
            ["ram_used_pct"],
            f"Evidencia: Uso RAM {ram_pct}%",
        )

    # 3. Actualización disponible
    upd = next((e for e in evidences if e["id"] == "app_upd" and e.get("verificacion") != "No disponible"), None)
    if upd:
        add(
            "adapt_update_avail",
            "Mantenimiento",
            f"Hay una actualización disponible ({upd['valor']}) para «{label}». ¿Qué riesgos o dependencias debo revisar antes de actualizar?",
            ["app_upd"],
            f"Evidencia: Versión disponible {upd['valor']}",
        )

    # 4. Archivo con hallazgo estructural (sintaxis inválida, WAL activo, comandos sensibles)
    if file_inspection:
        if file_inspection.get("syntax_error"):
            add(
                "adapt_file_syntax",
                "Diagnóstico",
                f"Se detectó un problema de sintaxis en «{label}» ({file_inspection['syntax_error']}). ¿Cómo corregirlo sin romper dependencias?",
                ["file_syntax"],
                f"Evidencia: {file_inspection['syntax_error']}",
            )
        if file_inspection.get("has_active_wal"):
            add(
                "adapt_sqlite_wal",
                "Seguridad",
                f"La base SQLite «{label}» tiene un WAL activo. ¿Por qué no debe copiarse directamente sin `.backup`?",
                ["sqlite_wal"],
                "Evidencia: WAL activo detectado",
            )
        if file_inspection.get("sensitive_cmds"):
            add(
                "adapt_shell_cmds",
                "Seguridad",
                f"El script «{label}» contiene operaciones sobre sistema/archivos ({', '.join(file_inspection['sensitive_cmds'][:3])}). ¿Qué precauciones tomar antes de ejecutarlo?",
                ["shell_cmds"],
                "Evidencia: Comandos sensibles detectados estáticamente",
            )

    # 5. Evaluación de riesgo pendiente/incompleta
    risk_verif = next((str(e["valor"]) for e in evidences if e["id"] == "sec_verif"), "")
    if risk_verif in ("Pendiente", "Incompleto", "Parcial"):
        add(
            "adapt_risk_incomplete",
            "Evaluación de riesgos",
            f"La evaluación de riesgo de «{label}» está {risk_verif.lower()}. ¿Qué comprobaciones faltan antes de tomar una decisión?",
            ["sec_verif"],
            f"Evidencia: Verificación {risk_verif}",
        )

    return out
