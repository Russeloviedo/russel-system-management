"""Optimizador de contexto y estimación de tokens para modelos locales y externos (RCE 2.0)."""

from __future__ import annotations

from typing import Any


def estimate_tokens(text: str) -> dict[str, Any]:
    # Estimación heurística (~4 caracteres por token en español/código), nunca presentada como conteo exacto
    chars = len(text or "")
    est = max(1, (chars + 3) // 4) if chars else 0
    return {
        "estimated_tokens": est,
        "exact": False,
        "note": "Estimación aproximada (~4 caracteres/token); no hay tokenizador exacto del modelo cargado.",
    }


def optimize_evidences(
    evidences: list[dict[str, Any]],
    max_items: int = 45,
    critical_ids: set[str] | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Elimina duplicados, prioriza evidencias observadas/críticas y advierte si se omiten elementos."""
    crit = critical_ids or set()
    seen: set[tuple[str, str]] = set()
    deduped: list[dict[str, Any]] = []
    for ev in evidences:
        key = (str(ev.get("id", "")), str(ev.get("valor", "")))
        if key in seen:
            continue
        seen.add(key)
        deduped.append(ev)

    def _score(ev: dict[str, Any]) -> tuple[int, int]:
        is_crit = 1 if ev.get("id") in crit else 0
        ver_rank = 3 if ev.get("verificacion") == "Observado directamente" else (2 if ev.get("verificacion") != "No disponible" else 0)
        return (is_crit, ver_rank)

    deduped.sort(key=_score, reverse=True)
    warnings: list[str] = []
    if len(deduped) > max_items:
        omitted = len(deduped) - max_items
        warnings.append(f"Se resumieron {omitted} evidencias secundarias para respetar el límite de contexto del modelo.")
        deduped = deduped[:max_items]
    return deduped, warnings
