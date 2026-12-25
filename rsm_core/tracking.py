import datetime
import json
import time
from datetime import date, timedelta
from pathlib import Path

import psutil

from rsm_core.inventory import job, live, metrics
from rsm_core.store import (
    BASE,
    HOME,
    clean,
    connect,
    dump,
    edge,
    get,
    node,
    now,
    put,
    rec,
    record,
    records,
    row,
    uid,
    write,
)

RULES = {
    "Documentar": 3,
    "Probar": 3,
    "Configurar": 7,
    "Proyecto sin avance": 15,
    "Sin uso observado": 30,
    "Actualización": 0,
    "Error": 0,
    "Respaldo": 7,
    "Revisión general": 30,
}


def migrate_preferences(c):
    """Migra de forma idempotente diagram_layout y custom_ai_questions desde config a claves propias."""
    cfg = get(c, "config", {})
    if not isinstance(cfg, dict):
        return False
    changed = False
    if "diagram_layout" in cfg:
        dl = cfg.pop("diagram_layout")
        changed = True
        if isinstance(dl, dict) and get(c, "diagram_layout") is None:
            put(
                c,
                "diagram_layout",
                {
                    "nodes": dl.get("nodes", {}) if isinstance(dl.get("nodes"), dict) else {},
                    "wires": dl.get("wires", {}) if isinstance(dl.get("wires"), dict) else {},
                },
            )
    if "custom_ai_questions" in cfg:
        qs = cfg.pop("custom_ai_questions")
        changed = True
        if isinstance(qs, list) and get(c, "custom_ai_questions") is None:
            clean_qs = [
                {"text": str(item.get("text", "")).strip()[:500], "scope": str(item.get("scope", "all"))}
                for item in qs
                if isinstance(item, dict) and str(item.get("text", "")).strip()
            ][:50]
            put(c, "custom_ai_questions", clean_qs)
    if changed:
        put(c, "config", cfg)
    return changed


def days(t):
    try:
        return (date.today() - date.fromisoformat(str(t)[:10])).days
    except (ValueError, TypeError):
        return 0


def state(c):
    if not c.in_transaction:
        c.execute("begin")
    cfg = dict(get(c, "config", {}))
    cfg["diagram_layout"] = get(
        c, "diagram_layout", cfg.get("diagram_layout", {"nodes": {}, "wires": {}})
    )
    cfg["custom_ai_questions"] = get(
        c, "custom_ai_questions", cfg.get("custom_ai_questions", [])
    )
    periods = RULES | cfg.get("rules", {})
    uses = {u["node"]: dict(u) for u in c.execute("select * from usage")}
    try:
        risks = {
            x["node_id"]: dict(x)
            for x in c.execute(
                "select node_id, risk_score, risk_level, origin_kind, protected, verification_status from risk_assessments"
            )
        }
    except Exception:
        risks = {}
    alerts = []
    nodes = []
    counts = {}
    today = date.today().isoformat()
    tasks = records(c, "kind='Tarea'", limit=-1)
    progress = {}
    for t in tasks:
        if t.get("state") == "Cancelada":
            continue
        for id in set([t["node"], t.get("project")]) - {None, ""}:
            v = progress.setdefault(id, [0, 0, 0, 0])
            v[1] += t.get("weight", 1)
            v[3] += 1
            if t.get("state") == "Completada":
                v[0] += t.get("weight", 1)
                v[2] += 1
            elif (
                any(t.get(k) and t[k] <= today for k in ("review", "due"))
                and id == t["node"]
            ):
                alerts.append(
                    dict(node=id, title=t["title"], reason="Tarea", key=t["id"])
                )
    last = {
        r[0]: r[1]
        for r in c.execute(
            "select node,max(time) from records where kind in ('Sesión','Avance','Decisión','Tarea completada') group by node"
        )
    }
    for r in c.execute("select * from nodes order by name collate nocase"):
        n = node(r)
        id = n["id"]
        kind = n["kind"]
        counts[kind] = counts.get(kind, 0) + 1
        if kind in ("Biblioteca", "Paquete", "Dependencia") and not (
            n.get("available") or n["manual"]
        ):
            continue
        n["usage"] = None if n.get("exclude") else uses.get(id)
        n["last"] = last.get(id)
        if id in risks:
            rk = risks[id]
            n.update(
                risk_score=rk["risk_score"],
                risk_level=rk["risk_level"],
                origin_kind=rk["origin_kind"],
                risk_protected=bool(rk["protected"]),
                simulated=(rk.get("verification_status") == "Verificado"),
            )
        if id in progress:
            w, total, done, num = progress[id]
            n.update(percent=round(100 * w / total), done=done, total=num)

        def alert(key, origin=None, force=False):
            delay = n.get("days", {}).get(key, periods.get(key, 0))
            if force or days(origin or n["created"]) >= delay:
                alerts.append(
                    dict(
                        node=id,
                        title=n["name"],
                        reason=key,
                        key=id
                        + "|"
                        + key
                        + "|"
                        + str(n.get("available") or n.get("review") or ""),
                    )
                )

        if n.get("review") and n["review"] <= today:
            alert("Revisión", force=True)
        if n.get("life") not in ("Eliminado", "Archivado") and not n.get("missing"):
            if n.get("doc") and not n.get("why") and n.get("kind") != "Dependencia":
                alert("Documentar")
            if (
                n.get("install") == "Instalado"
                and not n.get("verification")
                and kind in ("Aplicación", "Modelo")
            ):
                alert("Probar")
            if n.get("config") == "Incompleta":
                alert("Configurar")
            if n.get("available") and not n.get("package"):
                alert("Actualización", n.get("updateSeen"))
            if n.get("execution") == "Error" or n.get("health") == "Error":
                alert("Error")
            if kind == "Proyecto" and n.get("stage") not in (
                "Finalizado",
                "Pausado",
                "Archivado",
            ):
                alert("Proyecto sin avance", last.get(id))
            if id == "backup" and n.get("verification") != "Verificado":
                alert("Respaldo", n.get("reviewed"))
            if id == "map":
                alert("Revisión general", n.get("reviewed"))
            if kind in ("Aplicación", "Modelo", "Herramienta") and not n.get("exclude"):
                when = (
                    datetime.datetime.fromtimestamp(
                        float(n["usage"]["last"])
                    ).isoformat()
                    if n["usage"]
                    else n["created"]
                )
                n["recent"] = (
                    "Sin uso reciente observado"
                    if days(when) >= periods["Sin uso observado"]
                    else "Uso reciente"
                    if n["usage"]
                    else "Aún sin observaciones"
                )
                if n["recent"] == "Sin uso reciente observado":
                    alert("Sin uso observado", when)
        nodes.append(n)
    hidden = get(c, "hidden", {})
    alerts = [a for a in alerts if hidden.get(a["key"], "") <= today]
    edges = [
        list(r)
        for r in c.execute(
            "select * from edges where kind!='Depende de' and b not like 'pkg:%' and b not like 'npm:%' and b not like 'env:%:%' or proof!='Detectada'"
        )
    ]
    from rsm_core.incidents import summary_data as incident_summary_data
    return dict(
        notices=records(c, "kind='Inventario' and json_extract(body,'$.section') is not null and json_extract(body,'$.seenAt') is null", limit=-1),
        projectErrors=[list(x) for x in c.execute("select project_id,component_id from incidents where state not in ('Solucionado','Ignorado')")],
        nodes=nodes,
        edges=edges,
        counts=counts,
        tasks=tasks,
        alerts=alerts,
        config=cfg,
        rules=periods,
        hidden=hidden,
        sync=get(c, "sync"),
        logs=records(c, "kind!='Tarea'", limit=50),
        home=str(HOME),
        job=job,
        incidents=incident_summary_data(c),
    )


def context(c, id):
    r = row(c, id)
    if not r:
        raise ValueError("Ficha no encontrada")
    n = node(r)
    keys = "name kind desc why objective version install connection execution verification config health life stage next review problems solution notes path technologies modified".split()
    return {
        "component": {k: n[k] for k in keys if n.get(k)},
        "tasks": records(
            c,
            "(node=? or json_extract(body,'$.project')=?) and kind='Tarea'",
            (id, id),
            20,
        ),
        "recent": records(c, "node=? and kind not in ('Tarea','V1')", (id,), 6),
        "experiences": records(c, "node=? and kind='Experiencia'", (id,), 5),
        "links": [
            list(x)
            for x in c.execute(
                "select * from edges where a=? or b=? limit 40", (id, id)
            )
        ],
    }


def save_step(c, owner, key, values, expected=None):
    if not owner or not row(c, owner):
        raise ValueError("Falta el componente de la tarea")
    v = clean(values)
    ref = v.get("ref")
    if ref:
        match = c.execute(
            "select id from records where node=? and kind='Tarea' and json_extract(body,'$.ref')=?",
            (owner, ref),
        ).fetchone()
        if match:
            if key and key != match["id"]:
                raise ValueError("La referencia está en uso")
            key = match["id"]
    old = c.execute("select * from records where kind='Tarea' and id=?", (key,)).fetchone()
    if key and (not old or old["node"] != owner):
        raise ValueError("La tarea no pertenece a este componente")
    previous = json.loads(old["body"]) if old else {}
    if expected is not None and expected != previous.get("revision", 0):
        raise ValueError("La tarea cambió. Actualiza el plan antes de editar.")
    for field in ("node", "id", "kind", "time", "revision", "finished"):
        v.pop(field, None)
    v = previous | v
    if not v.get("title", "").strip():
        raise ValueError("Falta el título del paso")
    if v.get("project") and not row(c, v["project"]):
        raise ValueError("Proyecto no encontrado")
    v.setdefault("state", "Pendiente")
    if v["state"] not in ("Pendiente", "En progreso", "Bloqueada", "Completada", "Cancelada"):
        raise ValueError("Estado no válido")
    v.setdefault("priority", "Media")
    v.setdefault("origin", "Manual")
    v["weight"] = max(1, min(100, int(v.get("weight") or 1)))
    if old and not v.get("step"):
        v["step"] = c.execute(
            "select count(*) from records where kind='Tarea' and (node=? or json_extract(body,'$.project')=?) "
            "and (time,id) <= (?,?)",
            (v.get("project") or owner, v.get("project") or owner, old["time"],key),
        ).fetchone()[0]
    if not v.get("step"):
        last = c.execute(
            "select max(cast(json_extract(body,'$.step') as integer)),count(*) from records "
            "where kind='Tarea' and (node=? or json_extract(body,'$.project')=?)",
            (v.get("project") or owner, v.get("project") or owner),
        ).fetchone()
        v["step"] = max(last[0] or 0, last[1])+1
    v["step"] = max(1, int(v["step"]))
    v["started"] = v.get("started") or previous.get("started") or (old["time"] if old else now())
    if v["state"] == "Completada":
        v["finished"] = v.get("finished") or previous.get("finished") or now()
    else:
        v["finished"] = ""
    if previous == v:
        return key
    key = key or uid()
    v["revision"] = previous.get("revision", 0) + 1
    event = "Tarea completada" if v["state"] == "Completada" and previous.get("state") != "Completada" else "Seguimiento"
    record(c, owner, event, v["title"], v["state"]+" · "+(v.get("result") or v.get("due") or ""),
           taskId=key, project=v.get("project"), origin=v["origin"], before=previous, after=v)
    c.execute(
        "insert into records values(?,?,?,?,?) on conflict(id) do update set body=excluded.body",
        (key, owner, "Tarea", old["time"] if old else now(), dump(v)),
    )
    return key


def project_guide(c, project):
    n = node(row(c, project))
    tasks = records(c, "kind='Tarea' and (node=? or json_extract(body,'$.project')=?)",
                    (project, project), -1)
    tasks.sort(key=lambda t: (t["time"], t["id"]))
    for i, task in enumerate(tasks, 1):
        task["step"] = int(task.get("step") or i)
    tasks.sort(key=lambda t: t["step"])
    lines = ["# " + n["name"], "", "Registro exportado el " + now(),
             "Revisa rutas, versiones y paquetes en el destino antes de aplicar cambios.",
             "Este documento no instala programas ni contiene una copia de los archivos.", ""]
    def fields(data, pairs):
        for key, label in pairs:
            if data.get(key):
                lines.append("- **"+label+"**  "+str(data[key]))
    fields(n, [("objective","Objetivo"),("why","Motivo"),("version","Versión"),
               ("folder","Carpeta"),("path","Ruta"),("technologies","Tecnologías")])
    lines.extend(["", "## Dependencias y conexiones"])
    for other, relation, proof in c.execute(
            "select nodes.name,edges.kind,edges.proof from edges join nodes on nodes.id=edges.b where edges.a=?",(project,)):
        lines.append("- "+relation+" · "+other+" ("+proof+")")
    lines.extend(["", "## Pasos en orden"])
    for i, t in enumerate(tasks, 1):
        check = "x" if t.get("state")=="Completada" else " "
        lines.extend(["", f"### {t.get('step') or i}. {t['title']}", f"- [{check}] "+t.get("state","Pendiente")])
        fields(t, [("detail","Descripción"),("instructions","Cómo reproducirlo"),("next","Siguiente acción"),
                   ("result","Resultado"),("verification","Verificación"),("evidence","Evidencia"),
                   ("notes","Notas"),("finished","Finalización"),("origin","Última actualización")])
    lines.extend(["", "## Bitácora en orden cronológico"])
    for r in reversed(records(c, "kind!='Tarea' and (node=? or json_extract(body,'$.project')=? or json_extract(body,'$.taskId') in (select id from records where kind='Tarea' and json_extract(body,'$.project')=?))",(project,project,project),-1)):
        lines.extend(["", "### "+r["time"]+" · "+r["title"]])
        fields(r, [("detail","Resumen"),("changes","Cambios"),("tests","Pruebas"),("solution","Solución"),
                   ("result","Resultado"),("pending","Pendiente"),("evidence","Evidencia"),("origin","Origen")])
        fields(r.get("after", {}), [("instructions","Cómo reproducirlo"), ("evidence","Evidencia")])
    return "\n".join(lines)+"\n"


def update(c, op, p):
    c.execute("begin immediate")
    id = p.get("node")
    v = clean(p.get("values", {}))
    key = p.get("id")
    if op == "plan":
        if not row(c, id) or node(row(c,id))["kind"] != "Proyecto":
            raise ValueError("Selecciona un proyecto")
        return [save_step(c, id, step.get("id"), {"origin":p.get("origin","CLI local"), **step},
                          step.get("revision")) for step in p["steps"]]
    if op == "entry" and p["kind"] == "Tarea":
        return save_step(c, id, key, v, p.get("revision"))
    if op == "save":
        id = id or "manual:" + uid()
        r = row(c, id)
        if not v.get("name", "").strip():
            raise ValueError("Falta el nombre")
        if v.get("exclude"):
            c.execute("update usage set active=0 where node=?", (id,))
        if v.get("parent"):
            ancestor = v["parent"]
            seen = {id}
            while ancestor:
                if ancestor in seen or not row(c, ancestor):
                    raise ValueError("Jerarquía inválida")
                seen.add(ancestor)
                ancestor = node(row(c, ancestor)).get("parent")
        allowed = "family name kind category desc why objective project path version life health verification config review reviewed priority importance problems solution notes url next removed technologies stage installed execution install exclude parent command evidence days".split()
        patch = {k: v[k] for k in allowed if k in v}
        if r:
            m = json.loads(r["manual"])
            m.update(patch)
            write(
                c,
                id,
                r["name"],
                r["kind"],
                r["source"],
                json.loads(r["auto"]),
                m,
                r["seen"],
            )
        else:
            write(c, id, v["name"], v.get("kind", "Aplicación"), "Manual", {}, patch)
        if "parent" in patch:
            c.execute(
                "delete from edges where b=? and kind='Contiene' and proof='Jerarquía manual'",
                (id,),
            )
            if patch["parent"]:
                edge(c, patch["parent"], id, "Contiene", "Jerarquía manual")
        if "edges" in p:
            c.execute(
                "delete from edges where a=? and proof not in ('Detectada','Jerarquía manual')",
                (id,),
            )
            for target, typ, proof in p["edges"]:
                if proof == "Detectada" or not row(c, target):
                    raise ValueError("Relación inválida")
                edge(c, id, target, typ, proof)
        record(
            c,
            id,
            "Ficha",
            v["name"] + " · " + (v.get("life") or ("Modificación" if r else "Alta")),
            v.get("note")
            or v.get("why")
            or ", ".join(k for k in patch if not r or node(r).get(k) != patch[k]),
            origin="Manual",
        )
        return id
    if op == "entry":
        kind = p["kind"]
        if kind not in (
            "Tarea",
            "Sesión",
            "Experiencia",
            "Avance",
            "Decisión",
            "Diagnóstico",
            "Nota",
            "Revisión",
        ):
            raise ValueError("Tipo no válido")
        if not v.get("title", "").strip():
            raise ValueError("Falta el título")
        if v.get("project") and not row(c, v["project"]):
            raise ValueError("Proyecto no encontrado")
        old = c.execute(
            "select * from records where id=? and kind=?", (key, kind)
        ).fetchone()
        if key and not old:
            raise ValueError("No existe el registro")
        if old:
            record(c, id, "Edición", "Corrección de " + kind, rec(old)["title"])
        key = key or uid()
        c.execute(
            "insert into records values(?,?,?,?,?) on conflict(id) do update set body=excluded.body,node=excluded.node",
            (key, id, kind, old["time"] if old else now(), dump(v)),
        )
        return key
    if op == "unhide":
        put(c, "hidden", {})
        return True
    if op == "config":
        for x in v.get("rules", {}).values():
            if not isinstance(x, int) or not 0 <= x <= 3650:
                raise ValueError("Periodo inválido")
        migrate_preferences(c)
        v_clean = dict(v)
        if "diagram_layout" in v_clean:
            dl = v_clean.pop("diagram_layout")
            if not isinstance(dl, dict) or not isinstance(dl.get("nodes", {}), dict) or not isinstance(dl.get("wires", {}), dict):
                raise ValueError("Estructura diagram_layout inválida")
            put(c, "diagram_layout", {"nodes": dl.get("nodes", {}), "wires": dl.get("wires", {})})
        if "custom_ai_questions" in v_clean:
            qs = v_clean.pop("custom_ai_questions")
            if not isinstance(qs, list):
                raise ValueError("Estructura custom_ai_questions inválida")
            clean_qs = [
                {"text": str(item.get("text", "")).strip()[:500], "scope": str(item.get("scope", "all"))}
                for item in qs
                if isinstance(item, dict) and str(item.get("text", "")).strip()
            ][:50]
            put(c, "custom_ai_questions", clean_qs)
        if v_clean:
            base_cfg = {
                k: val
                for k, val in get(c, "config", {}).items()
                if k not in ("diagram_layout", "custom_ai_questions")
            }
            put(c, "config", base_cfg | v_clean)
        return True
    if op == "snooze":
        put(c, "hidden", get(c, "hidden", {}) | {key: p["until"]})
        record(c, id, "Revisión", p["action"], key)
        return True
    if op == "batch":
        for id in p["ids"]:
            r = row(c, id)
            m = json.loads(r["manual"])
            m.update(
                {
                    k: x
                    for k, x in v.items()
                    if x
                    and k
                    in ("why", "objective", "project", "priority", "review", "config")
                }
            )
            write(
                c,
                id,
                r["name"],
                r["kind"],
                r["source"],
                json.loads(r["auto"]),
                m,
                r["seen"],
            )
        record(
            c,
            None,
            "Documentación",
            "Documentación en grupo",
            str(len(p["ids"])) + " fichas",
        )
        return True
    raise ValueError("Acción desconocida")


def report(c, period, end=None, save=False):
    end = date.fromisoformat(end) if end else date.today()
    start = end - timedelta(days={"Día": 0, "Semana": 6, "Mes": 29}[period])
    records0 = records(
        c,
        "substr(time,1,10) between ? and ? and kind not in ('Informe','Tarea')",
        (str(start), str(end)),
        500,
    )
    lines = [
        f"Russel System Management (RSM) · {start} — {end}",
        "Cambios registrados en el periodo",
    ]
    for r in records0:
        lines.append(
            f"{r['time'][:10]} · {r['kind']} · {r['title']} · {r.get('detail', '')[:250]}"
        )
    lines += ["", "Pendientes actuales"]
    for r in records(c, "kind='Tarea'", limit=500):
        if r.get("state") not in ("Completada", "Cancelada"):
            lines.append(r["title"] + " · " + r.get("next", ""))
    lines += ["", "Revisión actual"]
    for r in c.execute(
        "select * from nodes where json_extract(auto,'$.available') is not null or json_extract(manual,'$.next') is not null or json_extract(manual,'$.config')='Incompleta' or json_extract(auto,'$.execution')='Error'"
    ):
        n = node(r)
        lines.append(
            n["name"]
            + " · "
            + str(
                n.get("available")
                or n.get("next")
                or n.get("config")
                or n.get("execution")
                or ""
            )
        )
    result = "\n".join(lines)
    for r in c.execute("select * from nodes where kind='Proyecto'"):
        n = node(r)
        lines.append(
            n["name"]
            + " · "
            + str(n.get("stage") or "Sin etapa")
            + " · "
            + str(n.get("next") or "Sin acción anotada")
        )
    lines += ["", "Experiencias y soluciones"]
    for x in records0:
        if x["kind"] in ("Sesión", "Experiencia"):
            lines.append(
                x["title"]
                + " · "
                + str(
                    x.get("verified")
                    or x.get("solution")
                    or x.get("result")
                    or "Revisar"
                )
            )
    lines += ["", "Candidatos a revisión"]
    for r in c.execute(
        "select nodes.name,usage.last from usage join nodes on nodes.id=usage.node where coalesce(json_extract(nodes.manual,'$.exclude'),0)=0 and nodes.kind in ('Aplicación','Herramienta','Modelo') and cast(usage.last as real)<?",
        (
            time.time()
            - get(c, "config", {}).get("rules", {}).get("Sin uso observado", 30)
            * 86400,
        ),
    ):
        lines.append(r["name"] + " · sin uso reciente observado")
    result = "\n".join(lines)
    if save:
        record(c, "map", "Informe", lines[0], result, key="report-" + period + str(end))
    return result


def diagnosis(c):
    issues = []

    def warn(id, msg):
        issues.append({"node": id, "title": msg})

    for r in c.execute(
        "select * from nodes where kind not in ('Paquete','Biblioteca')"
    ):
        n = node(r)
        id = n["id"]
        if n.get("execution") == "Error":
            warn(id, "Error de servicio · " + n["name"])
        if n.get("install") == "No detectado" and n.get("source") != "npm":
            warn(id, "Comprobar presencia · " + n["name"])
        if (
            n.get("source") != "npm"
            and n.get("path", "").startswith(("~/", "/"))
            and not Path(n["path"]).expanduser().exists()
        ):
            warn(id, "Ruta no encontrada · " + n["name"])
        if n.get("importance") == "Crítica" and n.get("execution") == "Detenido":
            warn(id, "Servicio crítico detenido · " + n["name"])
    m = metrics()
    if m["Disco"] > 90:
        warn("map", "Queda menos del 10 % de disco")
    if m.get("VRAM", 0) > 90:
        warn("gpu", "VRAM superior al 90 %")
    if m["RAM"] > 90:
        warn("ram", "RAM superior al 90 %")
    ports = live()["ports"]
    for num, id in [(11434, "ollama"), (8765, "web")]:
        if not any(x["port"] == num for x in ports):
            warn(id, f"Puerto esperado {num} sin escucha. Verificar configuración.")
        if len({x["pid"] for x in ports if x["pid"] and x["port"] == num}) > 1:
            warn(id, f"Posible conflicto TCP {num}")
    if not any(s.isup and k != "lo" for k, s in psutil.net_if_stats().items()):
        warn("map", "Sin interfaz activa salvo loopback")
    for r in c.execute("select * from nodes where kind='Dependencia' and source='npm'"):
        n = node(r)
        if n.get("install") == "No detectado" and not n.get("missing"):
            warn(n["id"], "Dependencia npm ausente de la ruta esperada · " + n["name"])
    if not any(BASE.glob("map-*.sqlite3")):
        warn("map", "Copia de SQLite pendiente")
    return issues


def periodic():
    with connect() as c:
        period = get(c, "config", {}).get("reports", "Manual")
        if period in ("Día", "Semana", "Mes"):
            last = get(c, "report-" + period)
            if not last or days(last) >= {"Día": 1, "Semana": 7, "Mes": 30}[period]:
                report(c, period, save=True)
                put(c, "report-" + period, now())
