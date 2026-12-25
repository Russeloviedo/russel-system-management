"""Detección, clasificación, asociación y memoria de soluciones de incidentes (V3)."""

from __future__ import annotations

import datetime
import email.utils
import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any

from rsm_core.devices import (
    collect_kernel_events,
    correlate_incident_device_and_timeline,
    get_current_boot_id,
    scan_live_devices,
)
from rsm_core.store import HOME, ROOT, clean, connect, dump, get, now, put, uid

SEVERITIES = ("Crítico", "Alto", "Medio", "Bajo", "Informativo")
SEVERITY_RANK = {s: i for i, s in enumerate(SEVERITIES)}

ORIGINS = (
    "Sistema operativo",
    "Hardware",
    "Controladores",
    "Aplicaciones",
    "Proyectos",
    "Inteligencia artificial",
    "Python",
    "Servicios",
    "Red",
    "Seguridad",
    "Almacenamiento",
    "Docker",
    "Bases de datos",
    "Otros",
)

STATES = (
    "Nuevo",
    "Pendiente",
    "En investigación",
    "En reparación",
    "Pendiente de verificación",
    "Solucionado",
    "Ignorado",
    "Recurrente",
)

DEFAULT_INCIDENT_CONFIG: dict[str, Any] = {
    "auto_scan": True,
    "interval_s": 60,
    "history_days": 7,
    "min_notify_severity": "Alto",
    "retention_days": 90,
    "extra_dirs": [],
    "sources": {
        "apport_crash": True,
        "journalctl_system": True,
        "journalctl_user": True,
        "systemd_failed": True,
        "coredumpctl": True,
        "kernel_dmesg": True,
        "rsm_internal": True,
        "custom_logs": True,
    },
}

_scan_lock = threading.Lock()


def get_config(c) -> dict[str, Any]:
    saved = get(c, "incident_config", {}) or {}
    cfg = {**DEFAULT_INCIDENT_CONFIG, **saved}
    cfg["sources"] = {**DEFAULT_INCIDENT_CONFIG["sources"], **(saved.get("sources") or {})}
    return cfg


def save_config(c, values: dict[str, Any]) -> dict[str, Any]:
    cur = get_config(c)
    for k in ("auto_scan", "interval_s", "history_days", "min_notify_severity", "retention_days", "extra_dirs"):
        if k in values:
            cur[k] = values[k]
    if "sources" in values and isinstance(values["sources"], dict):
        cur["sources"] = {**cur["sources"], **values["sources"]}
    cur["interval_s"] = max(15, min(3600, int(cur["interval_s"])))
    cur["history_days"] = max(1, min(90, int(cur["history_days"])))
    cur["retention_days"] = max(7, min(365, int(cur["retention_days"])))
    if cur["min_notify_severity"] not in SEVERITIES:
        cur["min_notify_severity"] = "Alto"
    put(c, "incident_config", cur)
    return cur


def _sanitize_text(text: str, limit: int = 3500) -> str:
    cleaned = str(clean(text or ""))
    # Redactar posibles rutas/credenciales en URLs o argumentos sensibles
    cleaned = re.sub(r"(?i)(--?(?:key|token|password|passwd|secret)\s*[= ]\s*)\S+", r"\1[omitido]", cleaned)
    return cleaned[:limit]


def _fingerprint(etype: str, title: str, component_id: str | None, device_id: str | None = None) -> str:
    norm_title = re.sub(r"\b\d+\b", "#", (title or "").lower().strip())
    norm_title = re.sub(r"0x[0-9a-f]+", "0x#", norm_title)
    base = f"{etype}|{norm_title[:120]}|{component_id or ''}|{device_id or ''}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:24]


def _occ_dedupe_key(boot_id: str | None, occ_time: str, title: str) -> str:
    norm_msg = re.sub(r"\b\d+\b", "#", (title or "").lower().strip())
    bucket = (occ_time or "")[:16]  # granularidad de minuto
    raw = f"{boot_id or ''}|{bucket}|{norm_msg[:140]}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def compute_lifecycle_state(
    state: str,
    last_seen: str,
    boot_id: str | None,
    current_boot_id: str,
    occurrences_count: int,
    connection_state: str | None,
    source_name: str | None = None,
) -> str:
    if state in ("Solucionado", "Ignorado"):
        return "Resuelto"
    if state == "Pendiente de verificación":
        return "Pendiente de verificación"
    if connection_state and connection_state.startswith("Desconectado"):
        return "Dispositivo desconectado"
    same_boot = bool(boot_id and current_boot_id and boot_id == current_boot_id)
    age_h = 9999.0
    try:
        dt = datetime.datetime.fromisoformat((last_seen or "").replace("Z", "+00:00"))
        age_h = (datetime.datetime.now().astimezone() - dt.astimezone()).total_seconds() / 3600.0
    except Exception:
        pass
    if state == "Recurrente" or (occurrences_count > 1 and (same_boot or age_h <= 24.0)):
        return "Recurrente"
    if same_boot and age_h <= 4.0:
        return "Activo"
    if source_name == "systemd_failed" and age_h <= 2.0:
        return "Activo"
    return "Histórico"


def build_human_diagnosis(
    title: str,
    etype: str,
    severity: str,
    lifecycle_state: str,
    assoc: dict[str, Any],
    corr: dict[str, Any],
    occurrences_count: int,
    executable: str | None = None,
    process_name: str | None = None,
) -> dict[str, Any]:
    """Construye explicación estructurada de 10 puntos en lenguaje humano sin inventar causas."""
    is_io = corr.get("is_io_error") or "i/o" in (title or "").lower()
    dev_name = corr.get("device_name")
    part = corr.get("partition_name")
    cap = corr.get("capacity_human")
    conn = corr.get("connection_state") or "No verificado"
    is_usb = bool(corr.get("is_removable")) or (corr.get("bus_type") == "usb")

    if is_io and (corr.get("had_disconnect") or is_usb):
        what_happened = "Linux intentó completar una operación de escritura o lectura cuando el dispositivo USB ya se había desconectado o dejó de responder."
        what_it_means = "Quedaron bloques pendientes de sincronización que no pudieron escribirse antes de perder la conexión con la unidad."
        if corr.get("had_suspend_resume"):
            why_it_happened = "Hecho comprobado: hubo un ciclo de suspensión/reanudación y desconexión USB cercanos. Causa probable: la memoria se desconectó o perdió alimentación durante la suspensión."
        else:
            why_it_happened = "Causa probable: extracción sin expulsar o pérdida de conexión USB durante una operación pendiente."
        affects_files = "Sí existe posibilidad de que archivos copiados justo antes de la desconexión hayan quedado incompletos o con inconsistencias."
        consequences = "El sistema operativo sigue funcionando con normalidad; solo podrían verse afectados archivos recientes en ese medio."
        how_to_fix = "Respaldar los archivos importantes y comprobar la integridad del dispositivo cuando vuelva a conectarse (sin formatearlo)."
    elif etype == "Servicio fallido":
        what_happened = f"Una unidad del sistema ({assoc.get('app_name') or title}) no pudo iniciarse o terminó con error."
        what_it_means = "El servicio no está activo o falló durante el arranque/sesión."
        why_it_happened = "Posible causa: configuración incompleta, dependencia faltante o recurso ocupado. Hipótesis por confirmar en registros."
        affects_files = "Generalmente no daña archivos personales, pero impide que esa función concreta opere."
        consequences = "La función asociada a ese servicio puede no estar disponible."
        how_to_fix = "Revisar la evidencia técnica y comprobar el estado del servicio tras verificar sus dependencias."
    elif etype in ("SIGABRT", "SIGSEGV", "SIGKILL") or "cierre inesperado" in (title or "").lower():
        what_happened = f"La aplicación o proceso ({assoc.get('app_name') or process_name or 'proceso'}) se cerró inesperadamente ({etype})."
        what_it_means = "El sistema detuvo el proceso de forma abrupta al detectar un fallo interno o de memoria."
        why_it_happened = "Hecho comprobado: señal de cierre registrada. Causa probable: fallo en biblioteca gráfica, memoria o excepción nativa."
        affects_files = "Solo podría perderse trabajo no guardado en ese programa en el momento del cierre."
        consequences = "El resto del sistema continúa estable si no se repite."
        how_to_fix = "Revisar la evidencia técnica y observar si ocurre de nuevo al repetir la misma acción."
    else:
        what_happened = f"Se registró un incidente de tipo «{etype}» ({title[:100]})."
        what_it_means = "El sistema o una aplicación dejó constancia de una condición anómala en los registros."
        why_it_happened = "Causa exacta pendiente de confirmar con los eventos cercanos."
        affects_files = "No hay evidencia directa de daño en archivos personales, salvo que el error indique fallos de escritura."
        consequences = "Depende de si el evento sigue repitiéndose en el arranque actual."
        how_to_fix = "Verificar si ocurre actualmente y revisar la evidencia técnica desplegable."

    involved = (
        f"{dev_name}{f' ({cap})' if cap else ''}{f' · {part}' if part else ''}"
        if dev_name
        else (assoc.get("app_name") or process_name or "Sistema")
    )
    active_now = (
        "Sí, se ha detectado actividad reciente en el arranque actual."
        if lifecycle_state in ("Activo", "Recurrente")
        else "No se han detectado nuevas ocurrencias en el arranque actual."
    )
    needs_action = (
        "Sí, requiere revisión por su gravedad o recurrencia."
        if lifecycle_state in ("Activo", "Recurrente") or severity in ("Crítico", "Alto")
        else "No requiere intervención urgente; conviene mantener seguimiento preventivo."
    )
    resp_proc = (
        f"{process_name} ({executable})" if (process_name and executable)
        else (process_name or "No identificable con los registros disponibles")
    )
    if corr.get("open_processes"):
        resp_proc += f" · Archivos abiertos ahora (no confirma escritura): {', '.join(corr['open_processes'][:3])}"

    evidence_pts = [
        f"Estado actual del incidente: {lifecycle_state}",
        f"Ocurrencias registradas: {occurrences_count}",
        f"Conexión del dispositivo: {conn}",
        f"Eventos correlacionados en línea de tiempo: {len(corr.get('timeline') or [])}",
    ]
    conf = corr.get("confidence") or assoc.get("confidence") or "Medio"
    if conf in ("Alta", "Media", "Baja"):
        conf = {"Alta": "Alto", "Media": "Medio", "Baja": "Bajo"}[conf]

    return {
        "what_happened": what_happened,
        "what_it_means": what_it_means,
        "why_it_happened": why_it_happened,
        "involved_target": involved,
        "is_active_now": active_now,
        "affects_files": affects_files,
        "consequences": consequences,
        "needs_action": needs_action,
        "how_to_fix": how_to_fix,
        "supporting_evidence": " · ".join(evidence_pts),
        "responsible_process": resp_proc,
        "confidence": conf,
    }


def _classify_event(text: str, source_name: str, signal: str | None = None, executable: str | None = None) -> tuple[str, str, str, str]:
    """Devuelve (severity, origin, error_type, human_desc)."""
    low = (text or "").lower()
    sig = (signal or "").upper()
    exe = (executable or "").lower()

    # Gravedad
    if sig in ("SIGSEGV", "SIGABRT", "SIGKILL") or any(k in low for k in ("out of memory", "oom-killer", "segmentation fault", "kernel panic", "i/o error", "corrupt")):
        severity = "Crítico"
    elif source_name == "systemd_failed" or any(k in low for k in ("traceback", "exception", "failed to start", "permission denied", "fatal", "sqlite", "crash")):
        severity = "Alto"
    elif any(k in low for k in ("timeout", "connection refused", "warning", "deprecated", "not found", "missing")):
        severity = "Medio"
    elif source_name == "apport_crash":
        severity = "Crítico"
    else:
        severity = "Bajo"

    # Origen (sin clasificar todo Python como Sistema operativo)
    if any(k in low for k in ("docker", "containerd")):
        origin = "Docker"
    elif any(k in low for k in ("sqlite", "database", "postgres", "foreign key")):
        origin = "Bases de datos"
    elif any(k in low for k in ("ollama", "vram", "rocm", "llm", "ashley")):
        origin = "Inteligencia artificial" if "ollama" in low or "vram" in low else "Proyectos"
    elif any(k in low for k in ("amdgpu", "drm", "gpu", "mesa", "vulkan", "driver")):
        origin = "Controladores"
    elif any(k in low for k in ("nvme", "ata", "ext4", "btrfs", "exfat", "smartd", "no space left", "sdb", "sda", "i/o error", "lost sync page write")):
        origin = "Almacenamiento"
    elif any(k in low for k in ("network", "wifi", "dns", "connection refused", "tailscale", "socket")):
        origin = "Red"
    elif any(k in low for k in ("permission denied", "apparmor", "auth", "unauthorized")):
        origin = "Seguridad"
    elif "python" in exe or "traceback" in low or "python" in low:
        origin = "Python"
    elif source_name == "systemd_failed" or ".service" in low:
        origin = "Servicios"
    elif source_name == "kernel_dmesg":
        origin = "Hardware" if any(k in low for k in ("cpu", "mce", "thermal", "usb", "pcie")) else "Sistema operativo"
    else:
        origin = "Aplicaciones"

    # Tipo de error y explicación humana
    if sig:
        etype = sig
        hdesc = f"Un proceso finalizó inesperadamente tras recibir la señal {sig}."
    elif "traceback" in low or "exception" in low:
        etype = "Excepción Python"
        hdesc = "Un programa o script en Python encontró una excepción no controlada."
    elif "out of memory" in low or "oom" in low:
        etype = "Falta de memoria (OOM)"
        hdesc = "El sistema cerró un proceso por agotamiento de memoria."
    elif source_name == "systemd_failed":
        etype = "Servicio fallido"
        hdesc = "Una unidad de systemd terminó con error o no pudo iniciarse."
    elif "sqlite" in low or "database" in low:
        etype = "Error de base de datos"
        hdesc = "Se detectó un fallo de lectura, escritura o integridad en una base de datos."
    elif "permission denied" in low:
        etype = "Permisos insuficientes"
        hdesc = "Un proceso intentó acceder a un recurso sin los permisos necesarios."
    elif "connection" in low or "timeout" in low:
        etype = "Fallo de conexión"
        hdesc = "Una conexión local o de servicio falló o agotó su tiempo de espera."
    else:
        etype = "Error del sistema"
        hdesc = "Se registró un incidente en los registros supervisados del equipo."

    return severity, origin, etype, hdesc


def associate_component(
    c,
    executable: str | None = None,
    cmdline: str | None = None,
    working_dir: str | None = None,
    evidence: str | None = None,
    unit_name: str | None = None,
) -> dict[str, Any]:
    """Asocia un incidente con una ficha existente sin depender solo de working_dir."""
    nodes = [
        dict(id=r["id"], name=r["name"], kind=r["kind"], source=r["source"], auto=json.loads(r["auto"]), manual=json.loads(r["manual"]))
        for r in c.execute("SELECT id, name, kind, source, auto, manual FROM nodes")
    ]
    haystack_code = "\n".join(filter(None, [cmdline, evidence]))
    low_code = haystack_code.lower()
    low_exe = (executable or "").lower()
    low_unit = (unit_name or "").lower()

    # 1. Buscar rutas de proyectos registradas en cmdline o traceback (mayor prioridad que cwd)
    best_proj = None
    for n in nodes:
        if n["kind"] != "Proyecto":
            continue
        p = str(n["manual"].get("path") or n["auto"].get("path") or "").strip()
        if p and len(p) > 4 and p.lower() in low_code:
            best_proj = n
            break
    if best_proj:
        role = "Script de prueba" if any(k in low_code for k in ("test", "verify", "offscreen", "bench", "-c ")) else "Proyecto afectado"
        return {
            "component_id": best_proj["id"],
            "project_id": best_proj["id"],
            "app_name": best_proj["name"],
            "role": role,
            "confidence": "Alta",
        }

    # 2. Buscar servicio systemd exacto
    if low_unit:
        for n in nodes:
            if n["kind"] == "Servicio" and n["name"].lower() == low_unit:
                return {
                    "component_id": n["id"],
                    "project_id": None,
                    "app_name": n["name"],
                    "role": "Aplicación principal",
                    "confidence": "Alta",
                }

    # 3. Buscar por working_dir solo si coincide con la raíz de un proyecto y no hay otro destino en cmdline
    if working_dir:
        wlow = working_dir.rstrip("/").lower()
        for n in nodes:
            if n["kind"] != "Proyecto":
                continue
            p = str(n["manual"].get("path") or n["auto"].get("path") or "").rstrip("/").lower()
            if p and p == wlow:
                role = "Script de prueba" if any(k in low_code for k in ("test", "-c ", "pytest")) else "Proyecto afectado"
                return {
                    "component_id": n["id"],
                    "project_id": n["id"],
                    "app_name": n["name"],
                    "role": role,
                    "confidence": "Media",
                }

    # 4. Buscar por ejecutable o nombre de aplicación/paquete
    exe_name = Path(low_exe).name if low_exe else ""
    if exe_name:
        for n in nodes:
            if n["name"].lower() == exe_name or str(n["auto"].get("exec", "")).lower().endswith(exe_name):
                return {
                    "component_id": n["id"],
                    "project_id": n["id"] if n["kind"] == "Proyecto" else None,
                    "app_name": n["name"],
                    "role": "Proceso responsable",
                    "confidence": "Media",
                }

    return {"component_id": None, "project_id": None, "app_name": exe_name or unit_name or "Sistema", "role": "Proceso responsable", "confidence": "Baja"}


def _parse_apport_crash(path: Path) -> dict[str, Any] | None:
    """Parsea un archivo .crash de Apport omitiendo CoreDump, ProcMaps y ProcEnviron."""
    fields: dict[str, str] = {}
    cur_key: str | None = None
    skip_keys = {"CoreDump", "ProcMaps", "ProcEnviron", "JournalErrors"}
    try:
        with path.open("rb") as fh:
            for idx in range(2500):
                raw = fh.readline()
                if not raw:
                    break
                line = raw.decode("utf-8", errors="replace")
                if line.startswith((" ", "\t")):
                    if cur_key and cur_key not in skip_keys and len(fields.get(cur_key, "")) < 2500:
                        fields[cur_key] = (fields.get(cur_key, "") + "\n" + line.strip()).strip()
                    continue
                if ":" in line:
                    k, v = line.split(":", 1)
                    cur_key = k.strip()
                    if cur_key in skip_keys:
                        if cur_key == "CoreDump":
                            break
                        continue
                    fields[cur_key] = v.strip()
    except OSError:
        return None

    if not fields:
        return None

    iso_dt = now()
    if fields.get("Date"):
        try:
            dt = email.utils.parsedate_to_datetime(fields["Date"])
            iso_dt = dt.astimezone().isoformat(timespec="seconds")
        except Exception:
            pass

    sig_num = fields.get("Signal", "")
    sig_map = {"6": "SIGABRT", "11": "SIGSEGV", "9": "SIGKILL", "15": "SIGTERM"}
    sig_name = sig_map.get(sig_num, sig_num if sig_num.startswith("SIG") else (f"SIG({sig_num})" if sig_num else ""))

    stack = fields.get("StacktraceTop") or fields.get("Traceback") or fields.get("Title") or ""
    deps = []
    for lib in ("WebKit2", "webkit2gtk", "gtk-3", "GTK", "GLib", "glib", "Qt", "sqlite", "psutil"):
        if lib.lower() in (stack + "\n" + fields.get("Dependencies", "") + "\n" + fields.get("ProcCmdline", "")).lower():
            deps.append(lib)

    exe = fields.get("ExecutablePath", "")
    cmd = fields.get("ProcCmdline", "").replace("\x00", " ")
    cwd = fields.get("ProcCwd", "")
    title = fields.get("Title") or f"Cierre inesperado en {Path(exe).name or path.name}"
    evidence = _sanitize_text(
        f"Archivo: {path.name}\nEjecutable: {exe}\nComando: {cmd}\nSeñal: {sig_name}\n"
        + (f"Traza:\n{stack}" if stack else "")
    )
    return {
        "occurred_at": iso_dt,
        "source_name": "apport_crash",
        "title": title[:160],
        "executable": exe,
        "cmdline": cmd,
        "working_dir": cwd,
        "signal": sig_name,
        "version": fields.get("Package"),
        "dependencies": ", ".join(dict.fromkeys(deps)) or None,
        "evidence": evidence,
        "tech_desc": _sanitize_text(f"{fields.get('ProblemType', 'Crash')} · {exe} · {sig_name} · {fields.get('Package', '')}", 500),
    }


def _record_incident(c, item: dict[str, Any]) -> str:
    """Inserta o agrupa un incidente por huella normalizada; devuelve 'new'|'updated'|'recurrent'."""
    ts = now()
    assoc = associate_component(
        c,
        executable=item.get("executable"),
        cmdline=item.get("cmdline"),
        working_dir=item.get("working_dir"),
        evidence=item.get("evidence"),
        unit_name=item.get("unit_name"),
    )
    sev, origin, etype, hdesc = _classify_event(
        (item.get("title", "") + "\n" + item.get("evidence", "")),
        item["source_name"],
        signal=item.get("signal"),
        executable=item.get("executable"),
    )
    if item.get("severity") in SEVERITIES:
        sev = item["severity"]
    title = item.get("title") or etype
    occ_time = item.get("occurred_at") or ts
    boot_id = item.get("boot_id") or get_current_boot_id()
    corr = correlate_incident_device_and_timeline(
        c, title=title, evidence=item.get("evidence") or "", occurred_at=occ_time, boot_id=boot_id
    )
    if corr.get("is_io_error") and corr.get("is_removable"):
        origin = "Almacenamiento"
        etype = "Error de escritura en memoria USB"
        hdesc = "Linux intentó completar una operación de escritura cuando la memoria USB ya se había desconectado."
    fp = _fingerprint(etype, title, assoc.get("component_id"), corr.get("device_id"))
    dkey = _occ_dedupe_key(boot_id, occ_time, title)

    existing = c.execute("SELECT * FROM incidents WHERE fingerprint=?", (fp,)).fetchone()
    if existing:
        # Evitar duplicar el mismo evento si proviene de varias fuentes (ej. journalctl -k y journalctl sistema)
        dup = c.execute(
            "SELECT 1 FROM incident_occurrences WHERE incident_id=? AND (dedupe_key=? OR (occurred_at=? AND source_name=?))",
            (existing["id"], dkey, occ_time, item["source_name"]),
        ).fetchone()
        if dup:
            return "duplicate"
        new_state = existing["state"]
        outcome = "updated"
        if existing["state"] == "Solucionado":
            new_state = "Recurrente"
            outcome = "recurrent"
        new_count = int(existing["occurrences_count"] or 1) + 1
        new_last = max(existing["last_seen"], occ_time)
        life = compute_lifecycle_state(
            new_state, new_last, boot_id, get_current_boot_id(), new_count, corr.get("connection_state"), item["source_name"]
        )
        proc_name = Path(item["executable"]).name if item.get("executable") else item.get("unit_name")
        diag = build_human_diagnosis(title, etype, sev, life, assoc, corr, new_count, item.get("executable"), proc_name)
        c.execute(
            """UPDATE incidents SET occurrences_count=?, last_seen=?, state=?, lifecycle_state=?,
               detected_at=?, boot_id=COALESCE(boot_id, ?), device_id=COALESCE(device_id, ?),
               device_name=COALESCE(device_name, ?), partition_name=COALESCE(partition_name, ?),
               connection_state=?, diagnosis_json=?, timeline_json=? WHERE id=?""",
            (
                new_count, new_last, new_state, life, ts, boot_id,
                corr.get("device_id"), corr.get("device_name"), corr.get("partition_name"),
                corr.get("connection_state"), dump(diag), dump(corr.get("timeline") or []),
                existing["id"],
            ),
        )
        c.execute(
            """INSERT INTO incident_occurrences(id, incident_id, occurred_at, detected_at, source_name, pid, working_dir, executable, signal, error_code, evidence, metrics_json, boot_id, dedupe_key)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (uid(), existing["id"], occ_time, ts, item["source_name"], item.get("pid"), item.get("working_dir"),
             item.get("executable"), item.get("signal"), item.get("error_code"), item.get("evidence"),
             dump(item["metrics"]) if item.get("metrics") else None, boot_id, dkey),
        )
        return outcome

    inc_id = uid()
    proc_name = Path(item["executable"]).name if item.get("executable") else item.get("unit_name")
    life = compute_lifecycle_state(
        "Nuevo", occ_time, boot_id, get_current_boot_id(), 1, corr.get("connection_state"), item["source_name"]
    )
    diag = build_human_diagnosis(title, etype, sev, life, assoc, corr, 1, item.get("executable"), proc_name)
    causes = [diag["why_it_happened"]]
    if item.get("dependencies"):
        causes.insert(0, f"Interacción o fallo en dependencias: {item['dependencies']}.")

    c.execute(
        """INSERT INTO incidents(
            id, fingerprint, title, severity, origin, state, app_name, project_id, component_id,
            process_name, pid, executable, working_dir, version, source_name, error_type, error_code,
            signal, dependencies, tech_desc, human_desc, evidence, causes_json, confidence,
            association_role, association_confidence, occurrences_count, first_seen, last_seen, detected_at,
            lifecycle_state, boot_id, device_id, device_name, partition_name, connection_state, diagnosis_json, timeline_json
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            inc_id, fp, title, sev, origin, "Nuevo", assoc.get("app_name"), assoc.get("project_id"),
            assoc.get("component_id"), proc_name,
            item.get("pid"), item.get("executable"), item.get("working_dir"), item.get("version"),
            item["source_name"], etype, item.get("error_code"), item.get("signal"), item.get("dependencies"),
            item.get("tech_desc") or title, diag["what_happened"], item.get("evidence"), dump(causes), diag["confidence"],
            assoc.get("role"), assoc.get("confidence"), occ_time, occ_time, ts,
            life, boot_id, corr.get("device_id"), corr.get("device_name"), corr.get("partition_name"),
            corr.get("connection_state"), dump(diag), dump(corr.get("timeline") or []),
        ),
    )
    c.execute(
        """INSERT INTO incident_occurrences(id, incident_id, occurred_at, detected_at, source_name, pid, working_dir, executable, signal, error_code, evidence, metrics_json, boot_id, dedupe_key)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (uid(), inc_id, occ_time, ts, item["source_name"], item.get("pid"), item.get("working_dir"),
         item.get("executable"), item.get("signal"), item.get("error_code"), item.get("evidence"),
         dump(item["metrics"]) if item.get("metrics") else None, boot_id, dkey),
    )
    if assoc.get("component_id"):
        c.execute(
            "INSERT OR IGNORE INTO incident_component_links(incident_id, node_id, role, confidence, manual) VALUES(?,?,?,?,0)",
            (inc_id, assoc["component_id"], assoc.get("role", "Proceso responsable"), assoc.get("confidence", "Media")),
        )
    return "new"


def scan_incidents(c=None, crash_dir: Path | None = None, custom_entries: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Ejecuta una recolección incremental de incidentes sin bloquear ni pedir sudo."""
    if not _scan_lock.acquire(False):
        return {"busy": True, "added": 0}
    try:
        def _run(conn) -> dict[str, Any]:
            cfg = get_config(conn)
            ts = now()
            summary: dict[str, Any] = {"new": 0, "updated": 0, "recurrent": 0, "sources": {}}
            if custom_entries:
                for entry in custom_entries:
                    res = _record_incident(conn, entry)
                    if res in ("new", "updated", "recurrent"):
                        summary[res] += 1
                return summary

            sources_cfg = cfg["sources"]
            # 0. Dispositivos vivos y eventos de contexto del kernel
            try:
                scan_live_devices(conn)
                collect_kernel_events(conn, since_days=int(cfg["history_days"]))
            except Exception:
                pass
            # 1. /var/crash (Apport)
            cdir = crash_dir or Path("/var/crash")
            if sources_cfg.get("apport_crash", True):
                if not cdir.exists():
                    conn.execute("INSERT OR REPLACE INTO incident_sources VALUES('apport_crash',1,'No disponible','/var/crash no existe',?,0)", (ts,))
                elif not os.access(cdir, os.R_OK):
                    conn.execute("INSERT OR REPLACE INTO incident_sources VALUES('apport_crash',1,'Sin permisos','No se puede leer /var/crash',?,0)", (ts,))
                else:
                    found = 0
                    for p in sorted(cdir.glob("*.crash")):
                        if not os.access(p, os.R_OK):
                            continue
                        parsed = _parse_apport_crash(p)
                        if parsed:
                            found += 1
                            res = _record_incident(conn, parsed)
                            if res in ("new", "updated", "recurrent"):
                                summary[res] += 1
                    conn.execute("INSERT OR REPLACE INTO incident_sources VALUES('apport_crash',1,'Activa','Lectura de metadatos /var/crash',?,?)", (ts, found))

            # 2. journalctl (sistema, usuario, kernel)
            since_default = (datetime.datetime.now().astimezone() - datetime.timedelta(days=int(cfg["history_days"]))).strftime("%Y-%m-%d %H:%M:%S")
            for src_key, base_cmd in (
                ("journalctl_system", ["journalctl", "-p", "0..3", "-n", "60", "-o", "json", "--no-pager"]),
                ("journalctl_user", ["journalctl", "--user", "-p", "0..3", "-n", "60", "-o", "json", "--no-pager"]),
                ("kernel_dmesg", ["journalctl", "-k", "-p", "0..3", "-n", "40", "-o", "json", "--no-pager"]),
            ):
                if not sources_cfg.get(src_key, True):
                    conn.execute("INSERT OR REPLACE INTO incident_sources VALUES(?,0,'Desactivada','',?,0)", (src_key, ts))
                    continue
                st_row = conn.execute("SELECT cursor, last_ts FROM incident_scan_state WHERE source_name=?", (src_key,)).fetchone()
                cmd = list(base_cmd)
                if st_row and st_row["cursor"]:
                    cmd.extend(["--after-cursor", st_row["cursor"]])
                else:
                    cmd.extend(["--since", since_default])
                try:
                    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
                    if proc.returncode != 0:
                        conn.execute("INSERT OR REPLACE INTO incident_sources VALUES(?,1,'Sin permisos',?,?,0)", (src_key, proc.stderr.strip()[:140], ts))
                        continue
                    last_cursor = st_row["cursor"] if st_row else None
                    cnt = 0
                    for line in proc.stdout.splitlines():
                        if not line.strip():
                            continue
                        try:
                            obj = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        last_cursor = obj.get("__CURSOR") or last_cursor
                        msg = str(obj.get("MESSAGE", "")).strip()
                        if not msg:
                            continue
                        cnt += 1
                        usec = obj.get("__REALTIME_TIMESTAMP")
                        occ = datetime.datetime.fromtimestamp(int(usec) / 1e6).astimezone().isoformat(timespec="seconds") if usec else ts
                        res = _record_incident(conn, {
                            "occurred_at": occ,
                            "boot_id": obj.get("_BOOT_ID"),
                            "source_name": src_key,
                            "title": msg[:140],
                            "executable": obj.get("_EXE"),
                            "unit_name": obj.get("_SYSTEMD_UNIT") or obj.get("SYSLOG_IDENTIFIER"),
                            "pid": int(obj["_PID"]) if str(obj.get("_PID", "")).isdigit() else None,
                            "evidence": _sanitize_text(msg),
                        })
                        if res in ("new", "updated", "recurrent"):
                            summary[res] += 1
                    conn.execute("INSERT OR REPLACE INTO incident_scan_state VALUES(?,?,?,?)", (src_key, last_cursor, ts, ts))
                    conn.execute("INSERT OR REPLACE INTO incident_sources VALUES(?,1,'Activa','Consulta incremental journalctl',?,?)", (src_key, ts, cnt))
                except Exception as exc:
                    conn.execute("INSERT OR REPLACE INTO incident_sources VALUES(?,1,'Error',?,?,0)", (src_key, str(exc)[:140], ts))

            # 3. systemd failed units
            if sources_cfg.get("systemd_failed", True):
                cnt = 0
                for ucmd in (["systemctl", "--failed", "--output=json"], ["systemctl", "--user", "--failed", "--output=json"]):
                    try:
                        proc = subprocess.run(ucmd, capture_output=True, text=True, timeout=4)
                        if proc.returncode == 0 and proc.stdout.strip():
                            for u in json.loads(proc.stdout):
                                uname = u.get("unit")
                                if not uname:
                                    continue
                                cnt += 1
                                res = _record_incident(conn, {
                                    "occurred_at": ts,
                                    "source_name": "systemd_failed",
                                    "title": f"Unidad fallida: {uname}",
                                    "unit_name": uname,
                                    "evidence": _sanitize_text(f"{uname} · {u.get('active')}/{u.get('sub')} · {u.get('description', '')}"),
                                })
                                if res in ("new", "updated", "recurrent"):
                                    summary[res] += 1
                    except Exception:
                        pass
                conn.execute("INSERT OR REPLACE INTO incident_sources VALUES('systemd_failed',1,'Activa','Unidades systemd en fallo',?,?)", (ts, cnt))

            # 4. coredumpctl
            if sources_cfg.get("coredumpctl", True):
                if not shutil.which("coredumpctl"):
                    conn.execute("INSERT OR REPLACE INTO incident_sources VALUES('coredumpctl',1,'No disponible','coredumpctl no instalado en el sistema',?,0)", (ts,))
                else:
                    conn.execute("INSERT OR REPLACE INTO incident_sources VALUES('coredumpctl',1,'Activa','Disponible',?,0)", (ts,))

            # 5. rsm_internal (errores propios en records)
            if sources_cfg.get("rsm_internal", True):
                cnt = 0
                for r in conn.execute("SELECT id, node, time, body FROM records WHERE kind='Error' ORDER BY time DESC LIMIT 20"):
                    cnt += 1
                    body = json.loads(r["body"])
                    res = _record_incident(conn, {
                        "occurred_at": r["time"],
                        "source_name": "rsm_internal",
                        "title": body.get("title", "Error interno RSM"),
                        "evidence": _sanitize_text(body.get("detail", "")),
                    })
                    if res in ("new", "updated", "recurrent"):
                        summary[res] += 1
                conn.execute("INSERT OR REPLACE INTO incident_sources VALUES('rsm_internal',1,'Activa','Errores propios de System Map',?,?)", (ts, cnt))

            backfill_incidents(conn)
            put(conn, "incident_last_scan", ts)
            summary["last_scan"] = ts
            return summary

        if c is not None:
            return _run(c)
        with connect() as conn:
            return _run(conn)
    finally:
        _scan_lock.release()


def backfill_incidents(c) -> None:
    """Completa diagnóstico humano, dispositivo y ciclo de vida en incidentes antiguos sin borrar historial."""
    cur_boot = get_current_boot_id()
    rows = c.execute("SELECT * FROM incidents").fetchall()
    for row in rows:
        r = dict(row)
        corr = correlate_incident_device_and_timeline(
            c,
            title=r.get("title") or "",
            evidence=r.get("evidence") or "",
            occurred_at=r.get("last_seen") or r.get("first_seen") or now(),
            boot_id=r.get("boot_id"),
        )
        life = compute_lifecycle_state(
            r.get("state") or "Nuevo",
            r.get("last_seen") or "",
            r.get("boot_id"),
            cur_boot,
            int(r.get("occurrences_count") or 1),
            corr.get("connection_state") or r.get("connection_state"),
            r.get("source_name"),
        )
        etype = r.get("error_type") or "Error del sistema"
        if corr.get("is_io_error") and corr.get("is_removable"):
            etype = "Error de escritura en memoria USB"
        assoc = {
            "app_name": r.get("app_name"),
            "confidence": r.get("association_confidence") or r.get("confidence") or "Medio",
        }
        diag = build_human_diagnosis(
            r.get("title") or "",
            etype,
            r.get("severity") or "Medio",
            life,
            assoc,
            corr,
            int(r.get("occurrences_count") or 1),
            r.get("executable"),
            r.get("process_name"),
        )
        c.execute(
            """UPDATE incidents SET lifecycle_state=?, error_type=?, device_id=COALESCE(device_id, ?),
               device_name=COALESCE(device_name, ?), partition_name=COALESCE(partition_name, ?),
               connection_state=?, diagnosis_json=?, timeline_json=? WHERE id=?""",
            (
                life,
                etype,
                corr.get("device_id"),
                corr.get("device_name"),
                corr.get("partition_name"),
                corr.get("connection_state"),
                dump(diag),
                dump(corr.get("timeline") or []),
                r["id"],
            ),
        )


def summary_data(c) -> dict[str, Any]:
    rows = [
        dict(r)
        for r in c.execute(
            "SELECT id, severity, state, lifecycle_state, origin, app_name, last_seen, read_at, component_id, occurrences_count "
            "FROM incidents ORDER BY last_seen DESC"
        )
    ]
    cutoff_24h = (datetime.datetime.now().astimezone() - datetime.timedelta(hours=24)).isoformat(timespec="seconds")
    active = [r for r in rows if (r.get("lifecycle_state") or "") in ("Activo", "Pendiente de verificación") and r["state"] not in ("Solucionado", "Ignorado")]
    critical = [r for r in rows if r["severity"] == "Crítico" and r["state"] not in ("Solucionado", "Ignorado")]
    last24 = [r for r in rows if r["last_seen"] >= cutoff_24h]
    recurrent = [r for r in rows if (r.get("lifecycle_state") == "Recurrente" or r["state"] == "Recurrente" or int(r["occurrences_count"] or 1) > 1) and r["state"] not in ("Solucionado", "Ignorado")]
    historical = [r for r in rows if r.get("lifecycle_state") == "Histórico"]
    solved = [r for r in rows if r["state"] == "Solucionado" or r.get("lifecycle_state") == "Resuelto"]
    disconnected_devs = c.execute("SELECT COUNT(*) FROM device_profiles WHERE connection_state='Desconectado'").fetchone()[0]
    affected = {r["component_id"] for r in rows if r["component_id"] and r["state"] not in ("Solucionado", "Ignorado")}
    unread = [r for r in rows if not r["read_at"] and r["state"] not in ("Solucionado", "Ignorado")]

    by_day: dict[str, int] = {}
    by_origin: dict[str, int] = {}
    by_app: dict[str, int] = {}
    for r in rows:
        day = (r["last_seen"] or "")[:10]
        if day:
            by_day[day] = by_day.get(day, 0) + 1
        by_origin[r["origin"]] = by_origin.get(r["origin"], 0) + 1
        app = r["app_name"] or "Sistema"
        by_app[app] = by_app.get(app, 0) + r["occurrences_count"]

    return {
        "counts": {
            "active": len(active),
            "critical": len(critical),
            "last_24h": len(last24),
            "recurrent": len(recurrent),
            "historical": len(historical),
            "solved": len(solved),
            "disconnected_devices": disconnected_devs,
            "affected_components": len(affected),
            "unread": len(unread),
        },
        "current_boot_id": get_current_boot_id(),
        "by_day": [{"label": k, "value": v} for k, v in sorted(by_day.items())[-14:]],
        "by_origin": [{"label": k, "value": v} for k, v in sorted(by_origin.items(), key=lambda x: -x[1])[:8]],
        "by_app": [{"label": k, "value": v} for k, v in sorted(by_app.items(), key=lambda x: -x[1])[:8]],
        "sources": [dict(s) for s in c.execute("SELECT * FROM incident_sources ORDER BY name")],
        "config": get_config(c),
        "last_scan": get(c, "incident_last_scan"),
    }


def list_incidents(c, filters: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    f = filters or {}
    where, args = [], []
    if f.get("severity"):
        where.append("severity=?")
        args.append(f["severity"])
    if f.get("state"):
        where.append("state=?")
        args.append(f["state"])
    if f.get("lifecycle"):
        where.append("lifecycle_state=?")
        args.append(f["lifecycle"])
    if f.get("source"):
        where.append("source_name=?")
        args.append(f["source"])
    if f.get("origin"):
        where.append("origin=?")
        args.append(f["origin"])
    if f.get("error_type"):
        where.append("error_type=?")
        args.append(f["error_type"])
    if f.get("device"):
        where.append("(device_id=? OR device_name LIKE ? OR partition_name LIKE ?)")
        args.extend([f["device"], f"%{f['device']}%", f"%{f['device']}%"])
    if f.get("component"):
        where.append("(component_id=? or app_name like ?)")
        args.extend([f["component"], f"%{f['component']}%"])
    if f.get("project"):
        where.append("project_id=?")
        args.append(f["project"])
    if f.get("boot_only") in (True, "1", "true"):
        cur_boot = get_current_boot_id()
        if cur_boot:
            where.append("boot_id=?")
            args.append(cur_boot)
    win = f.get("window")
    if win in ("24h", "7d", "30d"):
        hours = {"24h": 24, "7d": 24 * 7, "30d": 24 * 30}[win]
        cutoff = (datetime.datetime.now().astimezone() - datetime.timedelta(hours=hours)).isoformat(timespec="seconds")
        where.append("last_seen>=?")
        args.append(cutoff)
    if f.get("since"):
        where.append("last_seen>=?")
        args.append(f["since"])
    if f.get("q"):
        q = f"%{f['q']}%"
        where.append("(title like ? or human_desc like ? or tech_desc like ? or app_name like ? or device_name like ? or partition_name like ?)")
        args.extend([q, q, q, q, q, q])
    order = (
        "CASE lifecycle_state "
        "WHEN 'Activo' THEN 0 WHEN 'Recurrente' THEN 1 WHEN 'Pendiente de verificación' THEN 2 "
        "WHEN 'Dispositivo desconectado' THEN 3 WHEN 'Histórico' THEN 4 ELSE 5 END, "
        "CASE severity WHEN 'Crítico' THEN 0 WHEN 'Alto' THEN 1 WHEN 'Medio' THEN 2 WHEN 'Bajo' THEN 3 ELSE 4 END, "
        "last_seen DESC LIMIT 250"
    )
    sql = "SELECT * FROM incidents" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY " + order
    rows = [dict(r) for r in c.execute(sql, args)]
    for r in rows:
        r["diagnosis"] = json.loads(r.get("diagnosis_json") or "{}")
    return rows


def incident_detail(c, inc_id: str) -> dict[str, Any]:
    row = c.execute("SELECT * FROM incidents WHERE id=?", (inc_id,)).fetchone()
    if not row:
        raise ValueError("Incidente no encontrado")
    d = dict(row)
    d["causes"] = json.loads(d.get("causes_json") or "[]")
    d["diagnosis"] = json.loads(d.get("diagnosis_json") or "{}")
    d["timeline"] = json.loads(d.get("timeline_json") or "[]")
    d["occurrences"] = [dict(r) for r in c.execute("SELECT * FROM incident_occurrences WHERE incident_id=? ORDER BY occurred_at DESC LIMIT 30", (inc_id,))]
    d["actions"] = [dict(r) for r in c.execute("SELECT * FROM incident_actions WHERE incident_id=? ORDER BY time DESC LIMIT 30", (inc_id,))]
    d["solutions"] = [dict(r) for r in c.execute("SELECT * FROM incident_solutions WHERE incident_id=? OR fingerprint=? ORDER BY created_at DESC LIMIT 10", (inc_id, d["fingerprint"]))]
    d["links"] = [dict(r) for r in c.execute("SELECT * FROM incident_component_links WHERE incident_id=?", (inc_id,))]
    if d.get("device_id"):
        dev = c.execute("SELECT * FROM device_profiles WHERE device_id=?", (d["device_id"],)).fetchone()
        d["device"] = dict(dev) if dev else None
    else:
        d["device"] = None
    return d


def reverify_incident(c, inc_id: str) -> dict[str, Any]:
    scan_live_devices(c)
    r = c.execute("SELECT * FROM incidents WHERE id=?", (inc_id,)).fetchone()
    if not r:
        raise ValueError("Incidente no encontrado")
    corr = correlate_incident_device_and_timeline(
        c, title=r["title"], evidence=r["evidence"] or "", occurred_at=r["last_seen"], boot_id=r["boot_id"]
    )
    life = compute_lifecycle_state(
        r["state"], r["last_seen"], r["boot_id"], get_current_boot_id(), int(r["occurrences_count"] or 1), corr.get("connection_state"), r["source_name"]
    )
    diag = build_human_diagnosis(
        r["title"], r["error_type"] or "Error del sistema", r["severity"], life,
        {"app_name": r["app_name"], "confidence": r["association_confidence"]}, corr, int(r["occurrences_count"] or 1),
        r["executable"], r["process_name"],
    )
    c.execute(
        "UPDATE incidents SET lifecycle_state=?, connection_state=?, diagnosis_json=?, timeline_json=?, detected_at=? WHERE id=?",
        (life, corr.get("connection_state"), dump(diag), dump(corr.get("timeline") or []), now(), inc_id),
    )
    c.execute("INSERT INTO incident_actions(id, incident_id, time, action_type, detail, actor) VALUES(?,?,?,?,?,?)",
              (uid(), inc_id, now(), "Reverificación", f"Estado verificado: {life}", "Sistema"))
    return incident_detail(c, inc_id)


def mark_reviewed(c, inc_id: str) -> dict[str, Any]:
    ts = now()
    c.execute("UPDATE incidents SET reviewed_at=?, read_at=COALESCE(read_at, ?) WHERE id=?", (ts, ts, inc_id))
    c.execute("INSERT INTO incident_actions(id, incident_id, time, action_type, detail, actor) VALUES(?,?,?,?,?,?)",
              (uid(), inc_id, ts, "Revisado", "Marcado como revisado por el usuario", "Usuario"))
    return incident_detail(c, inc_id)


def update_incident_state(c, inc_id: str, new_state: str, note: str = "") -> dict[str, Any]:
    if new_state not in STATES:
        raise ValueError("Estado de incidente no válido")
    ts = now()
    resolved = ts if new_state == "Solucionado" else None
    c.execute("UPDATE incidents SET state=?, resolved_at=COALESCE(?, resolved_at) WHERE id=?", (new_state, resolved, inc_id))
    c.execute("INSERT INTO incident_actions(id, incident_id, time, action_type, detail, actor) VALUES(?,?,?,?,?,?)",
              (uid(), inc_id, ts, "Cambio de estado", f"{new_state}" + (f" · {note}" if note else ""), "Usuario"))
    return incident_detail(c, inc_id)


def register_solution(c, inc_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    row = c.execute("SELECT fingerprint FROM incidents WHERE id=?", (inc_id,)).fetchone()
    if not row:
        raise ValueError("Incidente no encontrado")
    ts = now()
    c.execute(
        """INSERT INTO incident_solutions(id, incident_id, fingerprint, diagnosis, real_cause, procedure, files_modified, commands_sanitized, result, verification, notes, created_at)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            uid(), inc_id, row["fingerprint"],
            _sanitize_text(payload.get("diagnosis", ""), 600),
            _sanitize_text(payload.get("real_cause", ""), 600),
            _sanitize_text(payload.get("procedure", ""), 1200),
            _sanitize_text(payload.get("files_modified", ""), 600),
            _sanitize_text(payload.get("commands_sanitized", ""), 600),
            _sanitize_text(payload.get("result", ""), 600),
            _sanitize_text(payload.get("verification", ""), 400),
            _sanitize_text(payload.get("notes", ""), 600),
            ts,
        ),
    )
    c.execute("UPDATE incidents SET state='Solucionado', resolved_at=? WHERE id=?", (ts, inc_id))
    c.execute("INSERT INTO incident_actions(id, incident_id, time, action_type, detail, actor) VALUES(?,?,?,?,?,?)",
              (uid(), inc_id, ts, "Solución registrada", _sanitize_text(payload.get("real_cause", "Solución aplicada"), 200), "Usuario"))
    return incident_detail(c, inc_id)


def start_background_monitor(stop_event: threading.Event | None = None) -> threading.Thread:
    """Inicia supervisión inicial y periódica en segundo plano (sin bloquear ni usar GPU)."""
    ev = stop_event or threading.Event()

    def _loop():
        try:
            scan_incidents()
        except Exception:
            pass
        while not ev.is_set():
            interval = 60
            auto_on = True
            try:
                with connect() as c:
                    cfg = get_config(c)
                    interval = int(cfg.get("interval_s", 60))
                    auto_on = bool(cfg.get("auto_scan", True))
            except Exception:
                pass
            if ev.wait(max(15, interval)):
                break
            if auto_on:
                try:
                    scan_incidents()
                except Exception:
                    pass

    t = threading.Thread(target=_loop, daemon=True)
    t.start()
    return t
