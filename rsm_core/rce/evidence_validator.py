"""Validador estandarizado de evidencias, procedencia, vigencia y contradicciones (RCE 2.0)."""

from __future__ import annotations

import datetime
from typing import Any

from rsm_core.store import now


def make_evidence(
    ev_id: str,
    nombre: str,
    valor: Any,
    fuente: str,
    unidad: str = "",
    fecha_observacion: str = "",
    verificacion: str = "Observado directamente",
    confianza: str = "Alta",
    vigencia: str = "Actual",
    limitaciones: list[str] | None = None,
) -> dict[str, Any]:
    missing = valor is None or valor == ""
    obs_ts = fecha_observacion or ""
    if not missing and not obs_ts:
        obs_ts = now()
    if missing:
        verificacion = "No disponible"
        confianza = "Baja"
        vigencia = "No disponible"
    elif obs_ts:
        try:
            age_h = (
                datetime.datetime.now().astimezone()
                - datetime.datetime.fromisoformat(obs_ts).astimezone()
            ).total_seconds() / 3600.0
            if age_h > 48 and vigencia == "Actual":
                vigencia = "Desactualizado"
        except Exception:
            pass
    return {
        "id": ev_id,
        "nombre": nombre,
        "valor": valor if not missing else "No disponible",
        "unidad": unidad,
        "fuente": fuente,
        "fecha_observacion": obs_ts or "No disponible",
        "fecha_recopilacion": now(),
        "verificacion": verificacion,
        "confianza": confianza,
        "vigencia": vigencia,
        "limitaciones": list(limitaciones or []),
    }


def detect_contradictions(evidences: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Detecta valores distintos para el mismo id/nombre sin ocultar la discrepancia."""
    by_name: dict[str, list[dict[str, Any]]] = {}
    for ev in evidences:
        if ev.get("verificacion") == "No disponible":
            continue
        by_name.setdefault(ev["nombre"], []).append(ev)
    out: list[dict[str, Any]] = []
    for ev_list in by_name.values():
        vals = {str(x["valor"]) for x in ev_list}
        if len(vals) > 1:
            for x in ev_list:
                x["verificacion"] = "Contradictorio"
                if "Discrepancia entre fuentes" not in x["limitaciones"]:
                    x["limitaciones"].append("Discrepancia entre fuentes; revisar evidencia más reciente.")
        out.extend(ev_list)
    # Incluir los 'No disponible'
    for ev in evidences:
        if ev.get("verificacion") == "No disponible":
            out.append(ev)
    return out


def summarize_validation(evidences: list[dict[str, Any]]) -> dict[str, Any]:
    missing = [e["nombre"] for e in evidences if e["verificacion"] == "No disponible"]
    stale = [e["nombre"] for e in evidences if e["vigencia"] == "Desactualizado"]
    contradictory = [e["nombre"] for e in evidences if e["verificacion"] == "Contradictorio"]
    return {
        "total": len(evidences),
        "observadas": sum(1 for e in evidences if e["verificacion"] == "Observado directamente"),
        "faltantes": missing,
        "desactualizadas": stale,
        "contradictorias": contradictory,
    }
