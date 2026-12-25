"""Esquemas y constantes estandarizadas para Russel Context Engine 2.0."""

from __future__ import annotations

VERIFICATION_TYPES = (
    "Observado directamente",
    "Registrado manualmente",
    "Inferido",
    "Estimado",
    "Histórico",
    "Desactualizado",
    "No disponible",
    "Pendiente de verificación",
    "Contradictorio",
)

INTENT_CATEGORIES = (
    "Conocimiento",
    "Diagnóstico",
    "Seguridad",
    "Rendimiento",
    "Compatibilidad",
    "Optimización",
    "Mantenimiento",
    "Dependencias",
    "Desarrollo de software",
    "Redes",
    "Inteligencia artificial",
    "Almacenamiento",
    "Solución de errores",
    "Evaluación de riesgos",
    "Casos de uso",
)

DEPTH_LEVELS = ("basico", "avanzado", "completo")

DYNAMIC_VARIABLES = (
    "{nombre}",
    "{tipo}",
    "{categoria}",
    "{subcategoria}",
    "{fabricante}",
    "{modelo}",
    "{version}",
    "{capacidad}",
    "{ram_total}",
    "{ram_disponible}",
    "{vram_total}",
    "{vram_disponible}",
    "{temperatura}",
    "{cuantizacion}",
    "{parametros}",
    "{estado}",
    "{ruta}",
    "{dependencias}",
    "{ultimo_error}",
    "{uso_actual}",
    "{fecha_observacion}",
    "{proyecto}",
)

RESPONSE_FORMAT_UNIFIED = {
    "directa": "Respuesta directa y breve al punto de la pregunta.",
    "coloquial": "### En palabras simples (coloquial)\nExplicación clara y cotidiana.",
    "tecnica": "### Detalle técnico\nExplicación técnica precisa, evidencias usadas, recomendaciones y datos faltantes si aplica.",
}
