"""Recolectores especializados de Redes, Seguridad, Aplicaciones, Servicios, Proyectos, Archivos, Contenedores, OS e Incidentes."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from rsm_core.rce.evidence_validator import make_evidence
from rsm_core.store import node, records


def collect_networks(c, n: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    ev: list[dict[str, Any]] = []
    nets = [node(r) for r in c.execute("SELECT * FROM nodes WHERE kind='Red' ORDER BY name LIMIT 15")]
    if nets:
        for net in nets[:8]:
            ev.append(make_evidence(f"net_{net['id']}", f"Red {net['name']}", net.get("desc") or net.get("ip") or net.get("state") or "Detectada", net.get("source") or "Inventario Red", fecha_observacion=net.get("seen") or ""))
    else:
        ev.append(make_evidence("net_none", "Interfaces de red", None, "Inventario Red"))
    return ev


def collect_security(c, n: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    ev: list[dict[str, Any]] = []
    if n:
        rk = c.execute("SELECT * FROM risk_assessments WHERE node_id=?", (n["id"],)).fetchone()
        if rk:
            ev.append(make_evidence("sec_risk", "Riesgo de desinstalación", f"{rk['risk_level']} ({rk['risk_score']}/100)", "Motor de riesgo RSM", fecha_observacion=rk["evaluated_at"], limitaciones=[rk["limitations"]] if rk["limitations"] else []))
            ev.append(make_evidence("sec_prot", "Protección del componente", "Protegido" if rk["protected"] else "No protegido", "Motor de riesgo RSM", fecha_observacion=rk["evaluated_at"]))
            ev.append(make_evidence("sec_verif", "Estado de verificación", rk["verification_status"], "Motor de riesgo RSM", fecha_observacion=rk["evaluated_at"]))
        else:
            ev.append(make_evidence("sec_risk", "Evaluación de riesgo", None, "Motor de riesgo RSM", limitaciones=["Pendiente de ejecutar simulación/verificación."]))
    sec_nodes = [node(r) for r in c.execute("SELECT * FROM nodes WHERE kind='Seguridad' LIMIT 10")]
    if sec_nodes:
        ev.append(make_evidence("sec_items", "Controles de seguridad detectados", ", ".join(x["name"] for x in sec_nodes[:8]), "Inventario Seguridad"))
    return ev


def collect_applications_services(c, n: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    ev: list[dict[str, Any]] = []
    if n:
        if n.get("package"):
            ev.append(make_evidence("app_pkg", "Paquete propietario", n["package"], "dpkg/APT", fecha_observacion=n.get("seen") or ""))
        if n.get("version"):
            ev.append(make_evidence("app_ver", "Versión instalada", n["version"], n.get("source") or "Inventario", fecha_observacion=n.get("seen") or ""))
        if n.get("available"):
            ev.append(make_evidence("app_upd", "Actualización disponible", n["available"], "APT/Registro"))
        parents = [r["name"] for r in c.execute("SELECT b.name FROM edges e JOIN nodes b ON b.id=e.a WHERE e.b=? LIMIT 15", (n["id"],))]
        children = [r["name"] for r in c.execute("SELECT b.name FROM edges e JOIN nodes b ON b.id=e.b WHERE e.a=? LIMIT 15", (n["id"],))]
        if parents:
            ev.append(make_evidence("rel_parents", "Dependiente / Pertenece a", ", ".join(parents), "Grafo RSM"))
        if children:
            ev.append(make_evidence("rel_children", "Dependencias / Contiene", ", ".join(children), "Grafo RSM"))
    return ev


def collect_projects(c, n: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    ev: list[dict[str, Any]] = []
    if n and n.get("kind") == "Proyecto":
        tasks = records(c, "kind='Tarea' and (node=? or json_extract(body,'$.project')=?)", (n["id"], n["id"]), limit=50)
        pending = [t for t in tasks if t.get("state") not in ("Completada", "Cancelada")]
        done = [t for t in tasks if t.get("state") == "Completada"]
        ev.append(make_evidence("proj_tasks_done", "Tareas completadas", len(done), "RSM Tareas"))
        ev.append(make_evidence("proj_tasks_pend", "Tareas pendientes", len(pending), "RSM Tareas"))
        if pending:
            ev.append(make_evidence("proj_next", "Próximas tareas", ", ".join(t.get("title", "?") for t in pending[:4]), "RSM Tareas"))
    return ev


def collect_files(c, n: dict[str, Any] | None = None, path_str: str = "") -> list[dict[str, Any]]:
    ev: list[dict[str, Any]] = []
    p_raw = path_str or (n.get("path") if n else "") or ""
    if p_raw:
        p = Path(p_raw)
        ev.append(make_evidence("file_path", "Ruta autorizada", str(p), "Sistema de archivos / RSM"))
        ev.append(make_evidence("file_ext", "Extensión", p.suffix or ("directorio" if p.is_dir() else "sin extensión"), "Sistema de archivos"))
        if p.exists() and not p.is_symlink():
            try:
                st = p.stat()
                ev.append(make_evidence("file_size", "Tamaño", st.st_size, "stat()", unidad="bytes"))
            except OSError:
                pass
    return ev


def collect_containers(c, n: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    ev: list[dict[str, Any]] = []
    ctrs = [node(r) for r in c.execute("SELECT * FROM nodes WHERE kind='Contenedor' OR source='Docker' LIMIT 15")]
    if ctrs:
        ev.append(make_evidence("docker_list", "Recursos Docker", ", ".join(x["name"] for x in ctrs[:10]), "Docker socket"))
    else:
        ev.append(make_evidence("docker_list", "Recursos Docker", None, "Docker", limitaciones=["Motor Docker sin contenedores activos o no accesible."]))
    return ev


def collect_operating_system(c, n: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    ev: list[dict[str, Any]] = []
    import platform
    ev.append(make_evidence("os_release", "Sistema operativo", platform.platform(), "platform"))
    upd_cnt = c.execute("SELECT COUNT(*) FROM nodes WHERE json_extract(auto,'$.available') IS NOT NULL").fetchone()[0]
    ev.append(make_evidence("os_updates", "Paquetes con actualización disponible", upd_cnt, "Inventario APT/Registros"))
    return ev


def collect_incidents(c, n: dict[str, Any] | None = None, category: str = "") -> list[dict[str, Any]]:
    ev: list[dict[str, Any]] = []
    if n:
        rows = [
            dict(r)
            for r in c.execute(
                "SELECT id, title, severity, state, lifecycle_state, last_seen, occurrences_count FROM incidents WHERE component_id=? OR project_id=? OR app_name LIKE ? ORDER BY last_seen DESC LIMIT 10",
                (n["id"], n["id"], f"%{n['name']}%"),
            )
        ]
    else:
        rows = [
            dict(r)
            for r in c.execute(
                "SELECT id, title, severity, state, lifecycle_state, last_seen, occurrences_count FROM incidents WHERE origin=? ORDER BY last_seen DESC LIMIT 8",
                (category,),
            )
        ]
    if rows:
        for r in rows[:6]:
            is_hist = r.get("lifecycle_state") in ("Histórico", "Resuelto") or r.get("state") in ("Solucionado", "Ignorado")
            ev.append(
                make_evidence(
                    f"inc_{r['id']}",
                    f"Incidente [{r['severity']} · {r.get('lifecycle_state') or r['state']}]",
                    f"{r['title']} (ocurrencias: {r['occurrences_count']})",
                    "Centro de errores",
                    fecha_observacion=r.get("last_seen") or "",
                    verificacion="Histórico" if is_hist else "Observado directamente",
                    vigencia="Histórico" if is_hist else "Actual",
                )
            )
    else:
        ev.append(make_evidence("inc_none", "Incidentes registrados", "0 incidentes asociados", "Centro de errores"))
    return ev
