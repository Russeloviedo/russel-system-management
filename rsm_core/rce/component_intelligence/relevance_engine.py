"""Motor de relevancia detectada (bloque superior de CIE): solo muestra hallazgos reales y verificables."""

from __future__ import annotations

from typing import Any

from rsm_core.rce.component_intelligence.schemas import FILE_LIMITS
from rsm_core.store import now


def build_relevance_block(
    component_id: str,
    profile_id: str,
    cls: dict[str, Any],
    evidences: list[dict[str, Any]],
    file_inspection: dict[str, Any] | None = None,
) -> dict[str, Any]:
    findings: list[dict[str, Any]] = []
    seen_titles: set[str] = set()

    def add_finding(fid: str, title: str, value: Any, source: str, verif: str = "Observado directamente", obs_at: str = "", conf: str = "Alta", lims: list[str] | None = None):
        if value in (None, "", "No disponible") or title in seen_titles:
            return
        seen_titles.add(title)
        findings.append({
            "id": fid,
            "title": title,
            "value": str(value),
            "source": source,
            "verification": verif,
            "observed_at": obs_at or now(),
            "confidence": conf,
            "limitations": list(lims or []),
        })

    # Si el archivo o componente está bloqueado por seguridad, no generar hallazgos ni mostrar bloque superior
    if file_inspection and file_inspection.get("inspection_status") == "blocked":
        return {
            "visible": False,
            "title": "",
            "summary": "",
            "confidence": "Baja",
            "evidence_ids": [],
            "findings": [],
            "all_findings_count": 0,
        }

    # 1. Hallazgos específicos de inspección de archivo (si existen)
    if file_inspection and file_inspection.get("findings"):
        for f in file_inspection["findings"]:
            add_finding(
                f.get("id", "file_f"),
                f["title"],
                f["value"],
                f.get("source", "Inspector de archivos"),
                f.get("verification", "Observado directamente"),
                f.get("observed_at", ""),
                f.get("confidence", "Alta"),
                f.get("limitations", []),
            )

    # 2. Hallazgos pertenecientes estrictamente al perfil seleccionado (sin mezclar CPU/GPU en sensores o archivos)
    by_id = {e["id"]: e for e in evidences}

    active_incs = [e for e in evidences if e["id"].startswith("inc_") and e["id"] != "inc_none" and e["verificacion"] == "Observado directamente"]
    if active_incs:
        add_finding("rel_inc", "Incidente activo", active_incs[0]["valor"], active_incs[0]["fuente"], "Observado directamente", active_incs[0].get("fecha_observacion", ""), "Alta")

    profile_keys: dict[str, tuple[tuple[str, str], ...]] = {
        "cpu_processor": (("hw_cpu_model", "Procesador"), ("cpu_cores_phys", "Núcleos físicos"), ("cpu_freq_cur", "Frecuencia actual")),
        "gpu_graphics": (("hw_gpu_model", "GPU detectada"), ("hw_gpu_driver", "Controlador gráfico")),
        "ram_memory": (("ram_total", "RAM total"), ("ram_avail", "RAM disponible"), ("swap_used", "Swap utilizado")),
        "motherboard": (("hw_board", "Placa madre"),),
        "ai_llm": (("ai_params", "Parámetros"), ("ai_quant", "Cuantización"), ("ai_size", "Tamaño")),
        "ai_coder": (("ai_params", "Parámetros"), ("ai_quant", "Cuantización"), ("ai_size", "Tamaño")),
        "ai_engine": (("ai_installed_list", "Modelos instalados"),),
        "app_general": (("app_pkg", "Paquete propietario"), ("app_upd", "Actualización disponible"), ("sec_risk", "Riesgo de desinstalación"), ("sec_prot", "Protección")),
        "app_browser": (("app_pkg", "Paquete propietario"), ("app_ver", "Versión instalada"), ("app_upd", "Actualización disponible")),
        "app_editor": (("app_pkg", "Paquete propietario"), ("app_ver", "Versión instalada"), ("app_upd", "Actualización disponible")),
        "app_multimedia": (("app_pkg", "Paquete propietario"), ("app_ver", "Versión instalada")),
        "service_systemd": (("sec_risk", "Riesgo"), ("rel_parents", "Dependientes")),
        "project_software": (("proj_tasks_pend", "Tareas pendientes"), ("proj_tasks_done", "Tareas completadas")),
        "sec_firewall": (("sec_items", "Controles de seguridad"),),
        "sec_general": (("sec_items", "Controles de seguridad"), ("sec_risk", "Riesgo")),
        "sensor_hardware": (),
    }
    allowed_keys = profile_keys.get(profile_id, ())
    for eid, label in allowed_keys:
        e = by_id.get(eid)
        if e and e.get("verificacion") not in ("No disponible", None):
            u = f" {e['unidad']}" if e.get("unidad") else ""
            add_finding(eid, label, f"{e['valor']}{u}", e["fuente"], e["verificacion"], e.get("fecha_observacion", ""), e.get("confianza", "Alta"), e.get("limitaciones"))

    if profile_id == "gpu_graphics":
        for e in evidences:
            if e["id"].endswith("_vram_total") and e.get("verificacion") != "No disponible":
                add_finding(e["id"], e["nombre"], f"{e['valor']} {e['unidad']}", e["fuente"], e["verificacion"], e.get("fecha_observacion", ""))
                break
    elif profile_id == "sensor_hardware":
        for e in evidences:
            if e["id"].startswith("temp_") and e.get("verificacion") != "No disponible":
                add_finding(e["id"], e["nombre"], f"{e['valor']} °C", e["fuente"], e["verificacion"], e.get("fecha_observacion", ""))
                break

    top_findings = findings[: FILE_LIMITS["max_findings"]]
    visible = len(top_findings) > 0
    if active_incs:
        title = "Requiere atención · Incidente activo detectado"
        summary = active_incs[0]["valor"]
    elif file_inspection and file_inspection.get("summary"):
        title = file_inspection.get("relevance_title") or "Relevancia detectada en el archivo"
        summary = file_inspection["summary"]
    elif visible:
        title = f"{cls.get('category', 'Componente')} · {cls.get('subcategory', '')}".strip(" ·")
        summary = " · ".join(f"{f['title']}: {f['value']}" for f in top_findings[:2])
    else:
        title = ""
        summary = ""

    return {
        "visible": visible,
        "title": title,
        "summary": summary,
        "confidence": top_findings[0]["confidence"] if visible else "Baja",
        "evidence_ids": [f["id"] for f in top_findings],
        "findings": top_findings,
        "all_findings_count": len(findings),
    }
