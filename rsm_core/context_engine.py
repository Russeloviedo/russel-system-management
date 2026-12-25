"""Fachada compatible de Russel Context Engine 2.0 (delega en el paquete modular rsm_core.rce)."""

from rsm_core.rce.classifier import classify_component
from rsm_core.rce.engine import build_prompt, collect_context, generate_questions

__all__ = ["classify_component", "collect_context", "generate_questions", "build_prompt"]
