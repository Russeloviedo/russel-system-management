"""Component Intelligence Engine (CIE) para Russel System Map V3."""

from rsm_core.rce.component_intelligence.engine import build_component_intelligence
from rsm_core.rce.component_intelligence.profile_registry import PROFILES, select_profile_id

__all__ = ["build_component_intelligence", "PROFILES", "select_profile_id"]
