"""Adaptador de proveedores IA locales vs externos (RCE 2.0)."""

from __future__ import annotations

from typing import Any

EXTERNAL_PROVIDERS = {"openai", "anthropic", "claude", "nvidia", "gemini", "codex"}


def adapt_for_provider(provider: str = "ollama") -> dict[str, Any]:
    p = (provider or "ollama").strip().lower()
    is_external = p in EXTERNAL_PROVIDERS
    return {
        "provider": p or "ollama",
        "is_external": is_external,
        "default_redact": is_external,
        "max_context_items": 36 if is_external else 55,
        "supports_system_role": p in ("openai", "anthropic", "claude", "nvidia", "ollama", "codex"),
    }
