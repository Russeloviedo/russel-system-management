"""Motor de preguntas especializadas, adaptativas y personalizadas con variables reales (RCE 2.0)."""

from __future__ import annotations

import hashlib
from typing import Any

from rsm_core.store import get


def _icon_profile(cls: dict[str, Any], meta: dict[str, Any], n: dict[str, Any] | None) -> str:
    ic = str(meta.get("icon") or "").lower()
    cat, sub, lvl = cls["category"], cls["subcategory"], cls["navigation_level"]
    kind = (n or {}).get("kind") or ""
    if ic == "memory-stick" or sub == "Memoria RAM":
        return "memoria_ram"
    if ic == "hard-drive" or cat == "Almacenamiento" or sub in ("NVMe", "SSD", "HDD", "Dispositivos USB"):
        return "almacenamiento"
    if ic == "wifi" or cat in ("Redes", "Red") or kind == "Red":
        return "redes"
    if ic == "container" or cat == "Docker" or kind == "Contenedor":
        return "docker"
    if ic == "folder-git-2" or cat == "Proyectos" or lvl == "proyecto":
        return "proyecto"
    if ic in ("file-text", "file") or lvl == "archivo":
        return "archivo"
    if ic == "cpu" or cat == "Hardware":
        return "hardware_cpu_gpu"
    if ic in ("settings", "cog") or cat == "Servicios" or kind == "Servicio":
        return "servicio"
    if ic in ("brain", "bot", "box") or cat == "Inteligencia artificial" or kind in ("Modelo", "Biblioteca", "Paquete", "Dependencia"):
        return "modulo_modelo"
    if ic in ("monitor", "sliders") or lvl == "mi_computadora" or cat in ("Sistema operativo", "Sistema"):
        return "equipo_sistema"
    if ic == "folder" or lvl in ("subcategoria", "categoria"):
        return "carpeta_rama"
    if ic in ("app-window", "layout-grid") or cat in ("Aplicaciones", "Seguridad"):
        return "aplicacion"
    return "carpeta_rama" if not n else "aplicacion"


def resolve_dynamic_variables(template: str, cls: dict[str, Any], evidences: list[dict[str, Any]], label: str, n: dict[str, Any] | None) -> str:
    by_id = {e["id"]: e for e in evidences}

    def val(ev_id: str, fallback: str = "No disponible") -> str:
        e = by_id.get(ev_id)
        if not e or e.get("verificacion") == "No disponible":
            return fallback
        u = f" {e['unidad']}" if e.get("unidad") else ""
        return f"{e['valor']}{u}"

    # Capacidad estricta del componente seleccionado (sin mezclar RAM del sistema con discos/GPUs)
    comp_cap = "No disponible"
    if cls["subcategory"] == "Memoria RAM":
        comp_cap = val("ram_total")
    elif cls["subcategory"] == "GPU":
        comp_cap = next((f"{e['valor']} {e['unidad']}".strip() for e in evidences if e["id"].endswith("_vram_total") and e["verificacion"] != "No disponible"), val("perf_VRAM GiB"))
    elif cls["category"] == "Almacenamiento":
        comp_cap = str((n or {}).get("capacity") or (n or {}).get("size") or "No disponible")
    elif cls["category"] == "Inteligencia artificial":
        comp_cap = val("ai_size")

    temp_ev = next((f"{e['valor']} °C" for e in evidences if e["id"].startswith("temp_") and e["verificacion"] != "No disponible"), "No disponible")
    last_err = next((str(e["valor"]) for e in evidences if e["id"].startswith("inc_") and e["verificacion"] != "No disponible"), "Ninguno")
    deps = val("rel_parents", "") or val("rel_children", "") or "Sin dependencias registradas"
    obs_date = next((str(e["fecha_observacion"]) for e in evidences if e.get("fecha_observacion") and e["fecha_observacion"] != "No disponible"), "No disponible")

    repl = {
        "{nombre}": label,
        "{tipo}": cls.get("specific_type") or cls["subcategory"],
        "{categoria}": cls["category"],
        "{subcategoria}": cls["subcategory"],
        "{fabricante}": str((n or {}).get("vendor") or (n or {}).get("manufacturer") or "No disponible"),
        "{modelo}": str((n or {}).get("model") or "No disponible"),
        "{version}": str((n or {}).get("version") or val("app_ver")),
        "{capacidad}": comp_cap,
        "{ram_total}": val("ram_total"),
        "{ram_disponible}": val("ram_avail"),
        "{vram_total}": next((f"{e['valor']} {e['unidad']}".strip() for e in evidences if e["id"].endswith("_vram_total") and e["verificacion"] != "No disponible"), "No disponible"),
        "{vram_disponible}": next((f"{e['valor']} {e['unidad']}".strip() for e in evidences if e["id"].endswith("_vram_free") and e["verificacion"] != "No disponible"), "No disponible"),
        "{temperatura}": temp_ev,
        "{cuantizacion}": val("ai_quant"),
        "{parametros}": val("ai_params"),
        "{estado}": str((n or {}).get("life") or "Activo"),
        "{ruta}": val("file_path", str((n or {}).get("path") or "No disponible")),
        "{dependencias}": deps,
        "{ultimo_error}": last_err,
        "{uso_actual}": val("perf_CPU", "No disponible"),
        "{fecha_observacion}": obs_date,
        "{proyecto}": label if cls["category"] == "Proyectos" else str((n or {}).get("project") or "No disponible"),
    }
    out = template
    matched = False
    for k, v in repl.items():
        if k in out:
            out = out.replace(k, v)
            matched = True
    return out if matched else f"{out} (sobre «{label}»)"


def generate_questions_for_context(c, ctx: dict[str, Any], target_meta: dict[str, Any], n: dict[str, Any] | None) -> dict[str, Any]:
    cls = ctx["classification"]
    evidences = ctx["evidences"]
    label = ctx["label"]
    cat, sub = cls["category"], cls["subcategory"]
    qs: list[dict[str, Any]] = []

    def add(purpose: str, text: str, priority: int = 50, adaptive: bool = False, reason: str = "", sug_depth: str = "avanzado"):
        qid = hashlib.sha1(f"{purpose}:{text}".encode()).hexdigest()[:12]
        qs.append({
            "id": qid,
            "purpose": purpose,
            "text": text,
            "priority": priority,
            "adaptive": adaptive,
            "adaptive_reason": reason,
            "suggested_depth": sug_depth,
            "custom": False,
        })

    # 1. Preguntas adaptativas en tiempo real basadas en evidencias reales
    active_incs = [
        e for e in evidences
        if e["id"].startswith("inc_") and e["id"] != "inc_none" and e["verificacion"] == "Observado directamente"
    ]
    if active_incs:
        add("Diagnóstico", f"Se detectaron {len(active_incs)} incidente(s) activo(s) en «{label}». ¿Cuál es la causa probable y cómo comprobarlo sin riesgo?", 98, True, f"Evidencia: {active_incs[0]['valor']}", "completo")

    ram_pct = next((float(e["valor"]) for e in evidences if e["id"] in ("ram_used_pct", "perf_RAM") and isinstance(e["valor"], (int, float))), 0.0)
    if ram_pct >= 80.0:
        add("Rendimiento", f"La memoria RAM está al {ram_pct}%. ¿Qué procesos ligados a «{label}» consumen más memoria?", 95, True, f"Evidencia: Uso RAM {ram_pct}%", "avanzado")

    max_temp = max((float(e["valor"]) for e in evidences if e["id"].startswith("temp_") and isinstance(e["valor"], (int, float))), default=0.0)
    if max_temp >= 80.0:
        add("Diagnóstico", f"Se registró una temperatura de {max_temp} °C. ¿Está dentro de límites normales para «{label}» o hay estrangulamiento térmico?", 96, True, f"Evidencia: Temperatura {max_temp} °C", "avanzado")

    risk_verif = next((str(e["valor"]) for e in evidences if e["id"] == "sec_verif"), "")
    if risk_verif in ("Pendiente", "Incompleto", "Parcial") and n and n.get("kind") in ("Aplicación", "Paquete", "Servicio"):
        add("Evaluación de riesgos", f"La evaluación de riesgo de «{label}» está {risk_verif.lower()}. ¿Qué comprobaciones faltan antes de tomar una decisión?", 90, True, f"Evidencia: Verificación {risk_verif}", "avanzado")

    # 2. 5 preguntas específicas por perfil de icono
    profile = _icon_profile(cls, target_meta, n)
    icon_templates = {
        "equipo_sistema": [
            ("Rendimiento", f"¿Cuál es el estado general de CPU, RAM, GPU y disco en «{label}» ahora mismo?", 88, "avanzado"),
            ("Diagnóstico", f"¿Hay errores o advertencias recientes en el arranque o kernel relacionados con «{label}»?", 85, "completo"),
            ("Mantenimiento", f"¿Qué actualizaciones del sistema están pendientes en «{label}» y si alguna requiere reinicio?", 82, "avanzado"),
            ("Rendimiento", f"¿Qué servicios o procesos consumen más recursos en «{label}» en este momento?", 78, "avanzado"),
            ("Optimización", f"¿Qué limpiezas seguras o respaldos conviene realizar hoy en «{label}»?", 74, "avanzado"),
        ],
        "hardware_cpu_gpu": [
            ("Rendimiento", f"¿Qué temperatura actual, frecuencias y límites térmicos tiene «{label}»?", 88, "avanzado"),
            ("Rendimiento", f"¿Cuál es el uso real de {'VRAM y cómputo' if sub == 'GPU' else 'núcleos/hilos'} en «{label}» y si existe cuello de botella?", 85, "avanzado"),
            ("Conocimiento", f"¿Qué controladores activos utiliza «{label}» en Linux y cómo está acelerado?", 80, "basico"),
            ("Compatibilidad", f"¿Qué modelos de IA locales o cargas pesadas soporta «{label}» con su {'VRAM' if sub == 'GPU' else 'capacidad'} actual?", 78, "completo"),
            ("Diagnóstico", f"¿Qué comprobación segura en solo lectura confirma la salud de «{label}»?", 74, "avanzado"),
        ],
        "memoria_ram": [
            ("Rendimiento", "¿Cuánta RAM física, caché y Swap quedan disponibles en este momento?", 88, "avanzado"),
            ("Rendimiento", "¿Qué procesos activos están consumiendo más memoria RAM ahora?", 85, "avanzado"),
            ("Diagnóstico", "¿El sistema está recurriendo a Swap y cuál es la causa principal?", 81, "avanzado"),
            ("Compatibilidad", "¿Qué margen real de RAM queda disponible para modelos de IA o contenedores Docker?", 78, "completo"),
            ("Optimización", "¿Qué ajustes seguros permiten liberar RAM sin afectar servicios críticos?", 74, "avanzado"),
        ],
        "almacenamiento": [
            ("Conocimiento", f"¿Qué espacio libre, particiones y punto de montaje tiene «{label}»?", 88, "basico"),
            ("Diagnóstico", f"¿Existen errores de lectura/escritura o desmontaje incorrecto registrados en «{label}»?", 85, "completo"),
            ("Seguridad", f"¿«{label}» es almacenamiento interno o extraíble y qué riesgo habría si se desconecta?", 82, "avanzado"),
            ("Mantenimiento", f"¿Qué carpetas o archivos grandes ocupan más espacio en «{label}»?", 76, "avanzado"),
            ("Seguridad", f"¿Cómo comprobar la integridad de «{label}» en modo solo lectura sin alterar datos?", 74, "avanzado"),
        ],
        "redes": [
            ("Conocimiento", f"¿Qué interfaces activas, dirección IP local y estado de enlace tiene «{label}»?", 88, "basico"),
            ("Seguridad", f"¿Qué puertos están en escucha en «{label}» y qué servicios los mantienen abiertos?", 85, "avanzado"),
            ("Compatibilidad", f"¿Cuál es el estado de la VPN / Tailscale y la conectividad local en «{label}»?", 80, "avanzado"),
            ("Diagnóstico", f"¿Se han registrado errores recientes de red, DNS o desconexiones en «{label}»?", 78, "completo"),
            ("Seguridad", f"¿Alguno de los puertos expuestos en «{label}» requiere restricción en el firewall?", 74, "avanzado"),
        ],
        "docker": [
            ("Rendimiento", f"¿Qué contenedores están activos o detenidos en «{label}» y cuántos recursos consumen?", 88, "avanzado"),
            ("Mantenimiento", f"¿Hay imágenes, capas o volúmenes sin uso en «{label}» ocupando espacio en disco?", 84, "avanzado"),
            ("Diagnóstico", f"¿Alguno de los contenedores de «{label}» presenta errores recientes o reinicios?", 81, "completo"),
            ("Seguridad", f"¿Qué redes y puertos expuestos tienen configurados los contenedores de «{label}»?", 78, "avanzado"),
            ("Conocimiento", f"¿Cuál es el estado del demonio/socket de «{label}» y sus permisos actuales?", 74, "basico"),
        ],
        "aplicacion": [
            ("Conocimiento", f"¿Qué es «{label}», qué paquete la instaló y cuándo se observó su último uso?", 86, "basico"),
            ("Mantenimiento", f"¿Tiene «{label}» alguna actualización disponible y qué cambios relevantes incluye?", 82, "avanzado"),
            ("Dependencias", f"¿Qué dependencias, servicios o proyectos están vinculados a «{label}»?", 80, "avanzado"),
            ("Diagnóstico", f"¿Existen errores o cierres inesperados recientes atribuidos a «{label}»?", 78, "completo"),
            ("Evaluación de riesgos", f"¿Qué impacto y riesgo real tendría desinstalar «{label}» según la simulación APT?", 75, "completo"),
        ],
        "servicio": [
            ("Conocimiento", f"¿Qué función cumple el servicio «{label}» y si arranca automáticamente con el sistema?", 88, "basico"),
            ("Diagnóstico", f"¿Cuál es el estado actual de «{label}» y qué errores muestra en journalctl?", 85, "completo"),
            ("Dependencias", f"¿Qué otros servicios o aplicaciones dependen de que «{label}» esté activo?", 82, "avanzado"),
            ("Rendimiento", f"¿Cuánta CPU y memoria RAM consume «{label}» en segundo plano?", 76, "avanzado"),
            ("Seguridad", f"¿Es seguro detener o deshabilitar «{label}» sin afectar funciones esenciales?", 74, "avanzado"),
        ],
        "proyecto": [
            ("Desarrollo de software", f"¿Cuál es el avance real, las tareas pendientes y el siguiente paso en «{label}»?", 88, "avanzado"),
            ("Diagnóstico", f"¿Hay errores, crashes o bloqueos técnicos registrados para «{label}»?", 85, "completo"),
            ("Dependencias", f"¿Qué tecnologías, entornos (Python/Node), servicios o modelos de IA utiliza «{label}»?", 82, "avanzado"),
            ("Conocimiento", f"¿Qué cambios o archivos se han trabajado recientemente en «{label}»?", 76, "basico"),
            ("Mantenimiento", f"¿Qué pruebas o documentación faltan para completar la etapa actual de «{label}»?", 74, "avanzado"),
        ],
        "carpeta_rama": [
            ("Conocimiento", f"¿Qué elementos agrupa la rama «{label}» y cuántos están activos actualmente?", 86, "basico"),
            ("Diagnóstico", f"¿Qué componentes dentro de «{label}» presentan errores o alertas pendientes?", 84, "completo"),
            ("Seguridad", f"Dentro de «{label}», ¿qué elementos son esenciales del sistema y cuáles son opcionales?", 80, "avanzado"),
            ("Dependencias", f"¿Cómo se relaciona «{label}» con el resto de áreas y proyectos del mapa?", 76, "avanzado"),
            ("Mantenimiento", f"¿Qué acciones rápidas de mantenimiento o limpieza recomiendas en «{label}»?", 74, "avanzado"),
        ],
        "archivo": [
            ("Conocimiento", f"Según su tipo ({sub}) y ubicación, ¿qué función cumple el archivo «{label}»?", 88, "basico"),
            ("Dependencias", f"¿A qué proyecto, servicio o aplicación pertenece «{label}»?", 84, "avanzado"),
            ("Mantenimiento", f"¿Cuándo se modificó por última vez «{label}» y si tiene actividad reciente?", 78, "basico"),
            ("Seguridad", f"¿Qué consecuencias tendría mover, editar o eliminar «{label}»?", 76, "avanzado"),
            ("Seguridad", f"¿Dónde y cómo conviene respaldar «{label}» antes de hacer cambios?", 72, "basico"),
        ],
        "modulo_modelo": [
            ("Casos de uso", f"¿Qué versión/parámetros tiene «{label}» y para qué tareas rinde mejor?", 88, "basico"),
            ("Compatibilidad", f"¿Cuánta VRAM/RAM requiere «{label}» según su cuantización y cabe en mi hardware actual?", 85, "completo"),
            ("Dependencias", f"¿Qué proyectos, aplicaciones o entornos dependen de «{label}»?", 82, "avanzado"),
            ("Optimización", f"¿Existe una versión más reciente o cuantización más rápida para «{label}»?", 76, "avanzado"),
            ("Diagnóstico", f"¿Cómo comprobar rápidamente que «{label}» está disponible y respondiendo bien?", 74, "avanzado"),
        ],
    }

    if cls["provisional"]:
        add("Conocimiento", f"La clasificación de «{label}» es provisional. ¿Qué comprobaciones de solo lectura permiten identificar su función real?", 89, sug_depth="basico")
    for p_name, q_txt, prio, s_depth in icon_templates.get(profile, icon_templates["aplicacion"]):
        add(p_name, q_txt, prio, sug_depth=s_depth)

    # 3. Preguntas personalizadas del usuario
    custom_raw = get(c, "custom_ai_questions", []) or []
    for idx, entry in enumerate(custom_raw):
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
            rendered = resolve_dynamic_variables(str(entry["text"]).strip(), cls, evidences, label, n)
            qs.append({
                "id": f"custom-{idx}",
                "purpose": "Personalizada",
                "text": rendered,
                "priority": 79,
                "adaptive": False,
                "adaptive_reason": "",
                "suggested_depth": "avanzado",
                "custom": True,
                "custom_index": idx,
            })

    qs.sort(key=lambda x: (-x["priority"], x["text"]))
    grouped: dict[str, list[dict[str, Any]]] = {}
    for q in qs:
        grouped.setdefault(q["purpose"], []).append(q)

    return {"questions": qs, "by_purpose": grouped, "icon_profile": profile}
