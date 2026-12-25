"""Motor de interpretación de intenciones multi-etiqueta para consultas de RCE 2.0."""

from __future__ import annotations

from typing import Any

_INTENT_RULES: tuple[tuple[str, tuple[str, ...], tuple[str, ...]], ...] = (
    ("Inteligencia artificial", ("modelo", "ollama", "llm", "ia", "cuantiz", "parametr", "parámetr", "vram", "tokens", "inferencia"), ("artificial_intelligence", "hardware", "performance")),
    ("Compatibilidad", ("puedo ejecutar", "compatible", "soporta", "cabe", "requiere", "alcanza", "14b", "7b", "hardware necesario"), ("hardware", "artificial_intelligence", "performance", "operating_system")),
    ("Rendimiento", ("cpu", "ram", "vram", "swap", "mhz", "frecuenc", "temp", "térmic", "calor", "rendim", "cuello", "consumo", "lento"), ("performance", "hardware")),
    ("Diagnóstico", ("error", "fallo", "crash", "incidente", "log", "journal", "por qué", "porque", "roto", "no funciona"), ("incidents", "services", "applications")),
    ("Solución de errores", ("solucion", "solución", "reparar", "arreglar", "corregir", "resolver"), ("incidents", "services")),
    ("Evaluación de riesgos", ("desinstalar", "eliminar", "borrar", "quitar", "riesgo", "impacto", "proteg"), ("applications", "services", "security")),
    ("Seguridad", ("firewall", "ufw", "puerto", "permiso", "ssh", "apparmor", "usuario", "certificad", "respaldo", "backup", "segur"), ("security", "networks")),
    ("Redes", ("red", "wifi", "ethernet", "ip", "dns", "vpn", "tailscale", "puerto", "conectividad"), ("networks", "security")),
    ("Almacenamiento", ("disco", "nvme", "ssd", "hdd", "usb", "partici", "montaje", "espacio", "libre", "smart", "i/o"), ("storage", "incidents")),
    ("Dependencias", ("dependen", "importa", "usa", "requiere", "afecta", "relacion"), ("applications", "services", "projects", "files")),
    ("Desarrollo de software", ("proyecto", "git", "commit", "tarea", "arquitectura", "python", "javascript", "sqlite", "prueba"), ("projects", "files")),
    ("Mantenimiento", ("actualiza", "pendiente", "limpiar", "sin uso", "mantenimiento", "revisar"), ("applications", "incidents", "storage")),
    ("Optimización", ("optimiz", "aceler", "mejorar", "reducir", "liberar"), ("performance", "hardware", "applications")),
    ("Casos de uso", ("para qué sirve", "para que sirve", "especialidad", "conviene", "compar"), ("artificial_intelligence", "applications")),
)


def detect_intents(question: str, category: str = "") -> dict[str, Any]:
    q = (question or "").strip().lower()
    intents: list[str] = []
    collectors: set[str] = set()
    for intent, kws, cols in _INTENT_RULES:
        if any(k in q for k in kws):
            intents.append(intent)
            collectors.update(cols)

    # Añadir recolector propio de la categoría del componente
    cat_map = {
        "Hardware": "hardware",
        "Sistema operativo": "operating_system",
        "Inteligencia artificial": "artificial_intelligence",
        "Aplicaciones": "applications",
        "Servicios": "services",
        "Redes": "networks",
        "Seguridad": "security",
        "Almacenamiento": "storage",
        "Proyectos": "projects",
        "Archivos": "files",
        "Docker": "containers",
        "Mi computadora": "performance",
    }
    if category in cat_map:
        collectors.add(cat_map[category])

    ambiguous = False
    if not intents:
        intents = ["Conocimiento"]
        if len(q) < 12:
            ambiguous = True

    simple_answer = any(
        k in q for k in ("cuánto espacio", "cuanto espacio", "cuánta ram", "cuanta ram", "qué versión", "que version", "qué ip", "que ip")
    ) and len(intents) <= 2

    return {
        "intents": intents,
        "collectors": sorted(collectors),
        "ambiguous": ambiguous,
        "simple_answer": simple_answer,
    }
