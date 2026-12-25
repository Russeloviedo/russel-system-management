"""Recolector especializado de Inteligencia Artificial (modelos, parámetros, cuantización, VRAM)."""

from __future__ import annotations

import json
import re
from typing import Any

from rsm_core.rce.evidence_validator import make_evidence
from rsm_core.store import node


def _extract_model_specs(n: dict[str, Any]) -> tuple[str, str, bool, bool]:
    # Priorizar campos reales del inventario RSM (params, quant) antes que inferir del nombre
    real_params = str(n.get("params") or n.get("parameter_size") or "").strip()
    real_quant = str(n.get("quant") or n.get("quantization") or "").strip()
    txt = f"{n.get('name', '')} {n.get('version', '')} {n.get('desc', '')}"
    m_param = re.search(r"\b(\d+(?:\.\d+)?[bBmM])\b", txt)
    m_quant = re.search(r"\b(Q\d+_[A-Z0-9_]+|FP16|BF16|INT[48]|MXFP4)\b", txt, re.I)
    params = real_params or (m_param.group(1).upper() if m_param else "")
    quant = real_quant or (m_quant.group(1).upper() if m_quant else "")
    return params, quant, bool(real_params), bool(real_quant)


def collect_ai(c, n: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    ev: list[dict[str, Any]] = []
    if n and n.get("kind") == "Modelo":
        params, quant, params_real, quant_real = _extract_model_specs(n)
        obs = n.get("seen") or ""
        ev.append(make_evidence("ai_model_name", "Modelo IA", n.get("name"), n.get("source") or "Ollama", fecha_observacion=obs))
        ev.append(make_evidence("ai_params", "Parámetros", params or None, "Inventario Ollama" if params_real else "Nombre del modelo", fecha_observacion=obs, verificacion="Observado directamente" if params_real else "Inferido"))
        ev.append(make_evidence("ai_quant", "Cuantización", quant or None, "Inventario Ollama" if quant_real else "Nombre del modelo", fecha_observacion=obs, verificacion="Observado directamente" if quant_real else "Inferido"))
        ev.append(make_evidence("ai_size", "Tamaño en disco", n.get("size") or n.get("capacity"), "Ollama/Inventario", unidad="GB" if isinstance(n.get("size"), (int, float)) else "", fecha_observacion=obs))
        ev.append(make_evidence("ai_engine", "Motor de inferencia", n.get("source") or "Ollama", "Inventario", fecha_observacion=obs))
        if n.get("execution"):
            ev.append(make_evidence("ai_exec", "Estado de ejecución", n.get("execution"), "Ollama", fecha_observacion=obs))

    models = [node(r) for r in c.execute("SELECT * FROM nodes WHERE kind='Modelo' ORDER BY name LIMIT 20")]
    if models:
        summary = []
        for m in models[:10]:
            p, q, _, _ = _extract_model_specs(m)
            tag = " ".join(x for x in (p, q) if x)
            summary.append(f"{m['name']}" + (f" [{tag}]" if tag else ""))
        ev.append(make_evidence("ai_installed_list", "Modelos instalados", ", ".join(summary), "Inventario Ollama/IA"))
    else:
        ev.append(make_evidence("ai_installed_list", "Modelos instalados", None, "Ollama", limitaciones=["Ollama no detectado o sin modelos instalados."]))
    return ev
