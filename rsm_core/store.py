"""Persistencia privada de Russel System Map. Los datos detectados no pisan las notas."""

import contextlib
import datetime
import hashlib
import json
import os
import re
import sqlite3
import uuid
from pathlib import Path

os.umask(0o077)
HOME = Path.home()
ROOT = Path(__file__).resolve().parent.parent
BASE = Path(os.getenv("RSM_DATA", HOME / ".local/share/russel-system-map"))
BASE.mkdir(mode=0o700, parents=True, exist_ok=True)
DB = BASE / "map.sqlite3"


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def uid():
    return uuid.uuid4().hex


def dump(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def clean(x):
    if isinstance(x, dict):
        return {
            k: clean(v)
            for k, v in x.items()
            if not re.search(
                "password|secret|credential|api[_-]?key|token|contraseña", k, re.I
            )
        }
    if isinstance(x, list):
        return [clean(v) for v in x]
    if isinstance(x, str):
        if re.search(
            r"(?i)(?:-----BEGIN .*PRIVATE KEY|(?:token|contraseña|password|passwd|secret|api[_-]?key|authorization)\s*[:= ]\s*\S+|bearer\s+\S+|(?:sk-|ghp_|github_pat_|AIza)[\w-]{15,}|://[^/\s]+:[^/\s]+@)",
            x,
        ):
            return "[dato sensible omitido]"
    return x


@contextlib.contextmanager
def connect():
    c = sqlite3.connect(DB, timeout=10)
    c.row_factory = sqlite3.Row
    c.execute("pragma foreign_keys=on")
    try:
        with c:
            yield c
    finally:
        c.close()


def init():
    with connect() as c:
        c.execute("pragma journal_mode=wal")
        if c.execute("pragma user_version").fetchone()[0] > 3:
            raise ValueError("Base más reciente")
        c.executescript("""
  BEGIN IMMEDIATE;
  CREATE TABLE IF NOT EXISTS nodes(id TEXT PRIMARY KEY,name TEXT NOT NULL,kind TEXT NOT NULL,source TEXT NOT NULL,seen TEXT,created TEXT NOT NULL,auto TEXT NOT NULL,manual TEXT NOT NULL);
  CREATE INDEX IF NOT EXISTS nk ON nodes(kind,name);
  CREATE INDEX IF NOT EXISTS ns ON nodes(source);
  CREATE TABLE IF NOT EXISTS edges(a TEXT REFERENCES nodes,b TEXT REFERENCES nodes,kind TEXT,proof TEXT,PRIMARY KEY(a,b,kind));
  CREATE INDEX IF NOT EXISTS eb ON edges(b);
  CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY,node TEXT REFERENCES nodes,kind TEXT,time TEXT,body TEXT);
  CREATE INDEX IF NOT EXISTS rn ON records(node,time DESC);
  CREATE INDEX IF NOT EXISTS rk ON records(kind,time DESC);
  CREATE TABLE IF NOT EXISTS prefs(k TEXT PRIMARY KEY,v TEXT);
  CREATE TABLE IF NOT EXISTS usage(node TEXT PRIMARY KEY REFERENCES nodes,last TEXT,n INTEGER,seconds INTEGER,active INTEGER);
  CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(id UNINDEXED,content,tokenize='unicode61 remove_diacritics 2');

  CREATE TABLE IF NOT EXISTS incidents(
    id TEXT PRIMARY KEY,
    fingerprint TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    severity TEXT NOT NULL,
    origin TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'Nuevo',
    app_name TEXT,
    project_id TEXT,
    component_id TEXT,
    process_name TEXT,
    pid INTEGER,
    executable TEXT,
    working_dir TEXT,
    version TEXT,
    source_name TEXT NOT NULL,
    error_type TEXT,
    error_code TEXT,
    signal TEXT,
    dependencies TEXT,
    tech_desc TEXT,
    human_desc TEXT,
    evidence TEXT,
    causes_json TEXT,
    confidence TEXT,
    association_role TEXT,
    association_confidence TEXT,
    occurrences_count INTEGER NOT NULL DEFAULT 1,
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    detected_at TEXT NOT NULL,
    resolved_at TEXT,
    read_at TEXT
  );
  CREATE INDEX IF NOT EXISTS inc_sev ON incidents(severity, last_seen DESC);
  CREATE INDEX IF NOT EXISTS inc_state ON incidents(state, last_seen DESC);
  CREATE INDEX IF NOT EXISTS inc_comp ON incidents(component_id, project_id);

  CREATE TABLE IF NOT EXISTS incident_occurrences(
    id TEXT PRIMARY KEY,
    incident_id TEXT NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    occurred_at TEXT NOT NULL,
    detected_at TEXT NOT NULL,
    source_name TEXT NOT NULL,
    pid INTEGER,
    working_dir TEXT,
    executable TEXT,
    signal TEXT,
    error_code TEXT,
    evidence TEXT,
    metrics_json TEXT
  );
  CREATE INDEX IF NOT EXISTS inc_occ_idx ON incident_occurrences(incident_id, occurred_at DESC);

  CREATE TABLE IF NOT EXISTS incident_sources(
    name TEXT PRIMARY KEY,
    enabled INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL,
    detail TEXT,
    last_scan TEXT,
    items_found INTEGER NOT NULL DEFAULT 0
  );

  CREATE TABLE IF NOT EXISTS incident_actions(
    id TEXT PRIMARY KEY,
    incident_id TEXT NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    time TEXT NOT NULL,
    action_type TEXT NOT NULL,
    detail TEXT,
    actor TEXT
  );

  CREATE TABLE IF NOT EXISTS incident_solutions(
    id TEXT PRIMARY KEY,
    incident_id TEXT NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    fingerprint TEXT NOT NULL,
    diagnosis TEXT,
    real_cause TEXT,
    procedure TEXT,
    files_modified TEXT,
    commands_sanitized TEXT,
    result TEXT,
    verification TEXT,
    notes TEXT,
    created_at TEXT NOT NULL
  );
  CREATE INDEX IF NOT EXISTS inc_sol_fp ON incident_solutions(fingerprint, created_at DESC);

  CREATE TABLE IF NOT EXISTS incident_component_links(
    incident_id TEXT NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    node_id TEXT NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    confidence TEXT NOT NULL,
    manual INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(incident_id, node_id)
  );

  CREATE TABLE IF NOT EXISTS incident_scan_state(
    source_name TEXT PRIMARY KEY,
    cursor TEXT,
    last_ts TEXT,
    updated_at TEXT NOT NULL
  );

  CREATE TABLE IF NOT EXISTS device_profiles(
    device_id TEXT PRIMARY KEY,
    commercial_name TEXT,
    vendor TEXT,
    model TEXT,
    serial TEXT,
    uuid TEXT,
    capacity_bytes INTEGER,
    capacity_human TEXT,
    bus_type TEXT,
    fs_type TEXT,
    dev_node TEXT,
    partitions_json TEXT,
    mountpoint TEXT,
    is_removable INTEGER NOT NULL DEFAULT 0,
    is_os_disk INTEGER NOT NULL DEFAULT 0,
    connection_state TEXT NOT NULL DEFAULT 'Desconocido',
    first_seen TEXT,
    last_connected TEXT,
    last_disconnected TEXT,
    updated_at TEXT NOT NULL,
    details_json TEXT
  );

  CREATE TABLE IF NOT EXISTS device_events(
    id TEXT PRIMARY KEY,
    device_id TEXT,
    dev_node TEXT,
    boot_id TEXT,
    event_type TEXT NOT NULL,
    event_time TEXT NOT NULL,
    summary TEXT NOT NULL,
    details_json TEXT
  );
  CREATE INDEX IF NOT EXISTS dev_ev_dev_idx ON device_events(device_id, event_time DESC);
  CREATE INDEX IF NOT EXISTS dev_ev_node_idx ON device_events(dev_node, event_time DESC);

  CREATE TABLE IF NOT EXISTS risk_assessments(
    node_id TEXT PRIMARY KEY REFERENCES nodes(id) ON DELETE CASCADE,
    package_name TEXT,
    package_version TEXT,
    origin_kind TEXT NOT NULL,
    usage_freq TEXT NOT NULL,
    functional_importance TEXT NOT NULL,
    risk_level TEXT NOT NULL,
    risk_score INTEGER NOT NULL DEFAULT 50,
    confidence TEXT NOT NULL,
    verification_status TEXT NOT NULL,
    protected INTEGER NOT NULL DEFAULT 0,
    simulation_json TEXT,
    rdeps_json TEXT,
    reasons_json TEXT,
    limitations TEXT,
    rules_version TEXT NOT NULL,
    evaluated_at TEXT NOT NULL
  );
  CREATE INDEX IF NOT EXISTS risk_level_idx ON risk_assessments(risk_level, evaluated_at DESC);

  PRAGMA user_version=3;
  COMMIT;""")
        _migrate_incidents_v3(c)
        from rsm_core.tracking import migrate_preferences
        migrate_preferences(c)


def _migrate_incidents_v3(c):
    inc_cols = {r[1] for r in c.execute("PRAGMA table_info(incidents)").fetchall()}
    for col, spec in (
        ("lifecycle_state", "TEXT NOT NULL DEFAULT 'Histórico'"),
        ("boot_id", "TEXT"),
        ("device_id", "TEXT"),
        ("device_name", "TEXT"),
        ("partition_name", "TEXT"),
        ("connection_state", "TEXT"),
        ("diagnosis_json", "TEXT"),
        ("timeline_json", "TEXT"),
        ("reviewed_at", "TEXT"),
    ):
        if col not in inc_cols:
            c.execute(f"ALTER TABLE incidents ADD COLUMN {col} {spec}")
    occ_cols = {r[1] for r in c.execute("PRAGMA table_info(incident_occurrences)").fetchall()}
    for col, spec in (("boot_id", "TEXT"), ("dedupe_key", "TEXT")):
        if col not in occ_cols:
            c.execute(f"ALTER TABLE incident_occurrences ADD COLUMN {col} {spec}")
    c.execute("CREATE INDEX IF NOT EXISTS inc_occ_dedupe_idx ON incident_occurrences(incident_id, dedupe_key)")
    c.execute("CREATE INDEX IF NOT EXISTS inc_life_idx ON incidents(lifecycle_state, severity, last_seen DESC)")
    c.execute("CREATE INDEX IF NOT EXISTS inc_dev_idx ON incidents(device_id, last_seen DESC)")


def get(c, k, default=None):
    r = c.execute("select v from prefs where k=?", (k,)).fetchone()
    return json.loads(r[0]) if r else default


def put(c, k, v):
    c.execute("insert or replace into prefs values(?,?)", (k, dump(v)))


def row(c, id):
    return c.execute("select * from nodes where id=?", (id,)).fetchone()


def node(r):
    a = json.loads(r["auto"])
    m = json.loads(r["manual"])
    return dict(
        a | m,
        detectedPath=a.get("path")
        if m.get("path") and m.get("path") != a.get("path")
        else None,
        id=r["id"],
        name=m.get("name") or r["name"],
        kind=m.get("kind") or r["kind"],
        source=r["source"],
        created=r["created"],
        seen=r["seen"],
        manual=m,
    )


def write(c, id, name, kind, source, auto, manual=None, stamp=None):
    stamp = stamp or now()
    old = row(c, id)
    if old and manual is None:
        manual = json.loads(old["manual"])
    manual = clean(manual or {})
    auto = clean(auto)
    a, m = dump(auto), dump(manual)
    if old and (
        old["name"],
        old["kind"],
        old["source"],
        old["auto"],
        old["manual"],
    ) == (name, kind, source, a, m):
        return
    c.execute(
        "insert into nodes values(?,?,?,?,?,?,?,?) on conflict(id) do update set name=excluded.name,kind=excluded.kind,source=excluded.source,seen=excluded.seen,auto=excluded.auto,manual=excluded.manual",
        (id, name, kind, source, stamp, old["created"] if old else stamp, a, m),
    )
    c.execute("delete from search where id=?", (id,))
    c.execute(
        "insert into search values(?,?)",
        (
            id,
            " ".join(
                str(x)
                for x in [
                    name,
                    kind,
                    source,
                    auto.get("desc", ""),
                    auto.get("path", ""),
                    *manual.values(),
                ]
            ),
        ),
    )


def edge(c, a, b, kind="Utiliza", proof="Detectada"):
    if a != b and row(c, a) and row(c, b):
        c.execute("insert or ignore into edges values(?,?,?,?)", (a, b, kind, proof))


def record(c, id, kind, title, detail="", stamp=None, key=None, **fields):
    key = key or uid()
    c.execute(
        "insert or ignore into records values(?,?,?,?,?)",
        (
            key,
            id,
            kind,
            stamp or now(),
            dump(clean(dict(title=title, detail=detail, **fields))),
        ),
    )
    return key


def rec(r):
    return dict(
        json.loads(r["body"]),
        id=r["id"],
        node=r["node"],
        kind=r["kind"],
        time=r["time"],
    )


def records(c, where="1", args=(), limit=200, offset=0):
    return [
        rec(r)
        for r in c.execute(
            "select * from records where "
            + where
            + " order by time desc,rowid desc limit ? offset ?",
            (*args, limit, offset),
        )
    ]


def legacy(c, d):
    if (
        not isinstance(d.get("nodes"), list)
        or not d["nodes"]
        or not isinstance(d.get("log"), list)
    ):
        raise ValueError("Formato V1 inválido")
    ids = {n["id"] for n in d["nodes"]}
    if len(ids) != len(d["nodes"]) or not all(
        isinstance(n["name"], str) and set(n["links"]) <= ids for n in d["nodes"]
    ):
        raise ValueError("Vínculos o fichas no válidos")
    for n in d["nodes"]:
        id = n["id"]
        kind = (
            "Proyecto"
            if id in ("desktop", "web")
            else "Modelo"
            if id.startswith("model:")
            else "Hardware"
            if id == "gpu"
            else "Red"
            if id in ("phone", "vpn")
            else "Seguridad"
            if id in ("backup", "access")
            else "Sistema"
            if id == "pc"
            else "Aplicación"
        )
        if not row(c, id):
            manual = {k: v for k, v in n.items() if k not in ("links", "name", "id")}
            manual["legacyName"] = n["name"]
            if n.get("status") == "Eliminado":
                manual["life"] = "Eliminado"
            write(c, id, n["name"], kind, "V1", {}, manual, d.get("time"))
        else:
            r = row(c, id)
            m = json.loads(r["manual"])
            for k in ("path", "desc", "status", "area", "g"):
                if k in n:
                    m.setdefault(k, n[k])
            write(c, id, r["name"], r["kind"], r["source"], json.loads(r["auto"]), m)
    for n in d["nodes"]:
        for target in n["links"]:
            edge(
                c,
                n["id"],
                target,
                "Ejecuta" if target.startswith("model:") else "Utiliza",
                "Manual V1",
            )
    for i, l in enumerate(d["log"]):
        record(
            c,
            l["id"] if l["id"] in ids else None,
            "V1",
            l["name"] + " · " + l["action"],
            l["detail"],
            l["time"],
            "v1-" + hashlib.sha256((str(i) + dump(l)).encode()).hexdigest(),
            legacy=l,
        )
    for k, v in d.get("packages", {}).items():
        if not row(c, "pkg:" + k):
            write(
                c, "pkg:" + k, k, "Paquete", "dpkg", {"version": v}, stamp=d.get("time")
            )
    if not get(c, "legacy"):
        put(
            c,
            "legacy",
            {
                "states": d.get("states", {}),
                "time": d.get("time"),
                "packages": d.get("packages", {}),
            },
        )
    return len(ids)


def backup():
    dest = BASE / (
        "map-"
        + datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        + "-"
        + uid()[:6]
        + ".sqlite3"
    )
    with connect() as c, contextlib.closing(sqlite3.connect(dest)) as out:
        c.backup(out)
        if (
            out.execute("pragma integrity_check").fetchone()[0] != "ok"
            or out.execute("pragma foreign_key_check").fetchall()
        ):
            raise ValueError("Copia inválida")
    with connect() as c:
        record(
            c,
            "map" if row(c, "map") else None,
            "Respaldo",
            "Copia SQLite verificada",
            str(dest),
        )
    return str(dest)


tables = ["nodes", "edges", "records", "prefs", "usage"]
v3_tables = [
    "nodes",
    "edges",
    "records",
    "prefs",
    "usage",
    "device_profiles",
    "device_events",
    "incidents",
    "incident_occurrences",
    "incident_sources",
    "incident_actions",
    "incident_solutions",
    "incident_component_links",
    "incident_scan_state",
    "risk_assessments",
]

_SECRET_PREF_RE = re.compile(r"(api[_-]?key|token|secret|password|credential|auth)", re.I)


def export(c):
    data = {"schema": 3}
    for t in v3_tables:
        rows = [list(r) for r in c.execute("select * from " + t)]
        if t == "prefs":
            rows = [r for r in rows if not _SECRET_PREF_RE.search(str(r[0]))]
        data[t] = rows
    return data


def restore(c, d):
    schema = d.get("schema")
    if schema not in (2, 3):
        return legacy(c, d)
    if not d.get("nodes") or not any(r[0] == "map" for r in d["nodes"]):
        raise ValueError("Copia incompleta")
    if not all(isinstance(d.get(t), list) for t in tables):
        raise ValueError("Faltan tablas")
    target_tables = v3_tables if schema == 3 else tables
    if schema == 3:
        missing_t = [t for t in v3_tables if t not in d]
        if missing_t:
            raise ValueError(f"Respaldo V3 incompleto; faltan tablas obligatorias: {', '.join(missing_t)}")
        for t in v3_tables:
            if not isinstance(d.get(t), list):
                raise ValueError(f"Tabla inválida en copia: {t}")
    for r in d["nodes"]:
        if (
            len(r) != 8
            or not all(isinstance(x, str) for x in r[:4])
            or not all(isinstance(json.loads(x), dict) for x in r[-2:])
        ):
            raise ValueError("Ficha inválida")
        manual = json.loads(r[-1])
        if not isinstance(manual.get("days", {}), dict) or any(
            type(x) is not int or x < 0 for x in manual.get("days", {}).values()
        ):
            raise ValueError("Periodo inválido")
    for r in d["records"]:
        body = json.loads(r[-1])
        if not isinstance(body, dict) or not isinstance(body.get("title"), str):
            raise ValueError("Registro inválido")
        if r[2] == "Tarea" and not isinstance(body.get("weight", 1), int):
            raise ValueError("Peso inválido")
    for k, v in d["prefs"]:
        obj = json.loads(v)
        if k == "config" and (
            not isinstance(obj, dict)
            or not isinstance(obj.get("rules", {}), dict)
            or any(type(i) is not int for i in obj.get("rules", {}).values())
        ):
            raise ValueError("Reglas inválidas")
    for t in reversed(v3_tables):
        c.execute("delete from " + t)
    c.execute("delete from search")
    for t in target_tables:
        rows = d.get(t) or []
        if not rows:
            continue
        col_count = len(c.execute(f"PRAGMA table_info({t})").fetchall())
        for r in rows:
            if len(r) != col_count:
                raise ValueError(f"Columnas inválidas en tabla {t}")
            if t == "nodes":
                id, name, k, s, seen, created, a, m = r
                write(c, id, name, k, s, json.loads(a), json.loads(m), seen)
                c.execute("update nodes set created=? where id=?", (created, id))
            else:
                if t in ("records", "prefs"):
                    if t == "prefs" and _SECRET_PREF_RE.search(str(r[0])):
                        continue
                    json.loads(r[-1])
                c.execute(
                    "insert into " + t + " values(" + ",".join("?" for x in r) + ")", r
                )
    if c.execute("pragma foreign_key_check").fetchall():
        raise ValueError("Referencias inválidas")
    from rsm_core.tracking import migrate_preferences, state

    migrate_preferences(c)
    state(c)
    return len(d["nodes"])


def seed_demo(c):
    """Inicializa una base de datos de demostración con datos ficticios portables (sin rutas personales)."""
    if row(c, "map"):
        return False
    ts = now()
    write(c, "map", "Equipo Demo Linux", "Sistema", "Sistema", {"os": "Ubuntu 24.04 LTS", "arch": "x86_64"}, {}, ts)
    write(c, "cpu", "CPU Demo 8-Core", "Hardware", "Hardware", {"model": "Demo CPU x86_64", "desc": "8 núcleos / 16 hilos"}, {}, ts)
    write(c, "gpu", "GPU Demo 8 GiB", "Hardware", "Hardware", {"model": "Demo GPU", "desc": "8 GiB VRAM", "driver": "mesa"}, {}, ts)
    write(c, "ram", "RAM Demo 16 GiB", "Hardware", "Hardware", {"capacity": "16 GiB"}, {}, ts)
    write(c, "disk:nvme0n1", "NVMe Demo 512 GB", "Almacenamiento", "lsblk", {"capacity": "512 GB", "bus": "nvme", "mountpoint": "/"}, {}, ts)
    write(c, "net:eth0", "eth0", "Red", "Red", {"ip": "192.0.2.10", "desc": "Ethernet Demo"}, {}, ts)
    write(c, "demo-proj", "Proyecto Demo", "Proyecto", "Proyecto", {"path": str(HOME / "demo-project")}, {"why": "Proyecto de demostración", "status": "En desarrollo"}, ts)
    write(c, "demo-app", "Editor Demo", "Aplicación", "dpkg", {"package": "gedit", "version": "46.0", "category": "Accesorios"}, {}, ts)
    write(c, "demo-svc", "systemd-journald.service", "Servicio", "systemd", {"active": "active"}, {}, ts)
    write(c, "model:demo-7b", "demo-llm:7b-q4_k_m", "Modelo", "Ollama", {"version": "7b", "quantization": "Q4_K_M", "size": "4.2 GB"}, {}, ts)
    edge(c, "map", "demo-proj", "Contiene", "Demo")
    edge(c, "demo-proj", "demo-app", "Utiliza", "Demo")
    edge(c, "demo-proj", "model:demo-7b", "Ejecuta", "Demo")
    record(c, "demo-proj", "Tarea", "Validar entorno de demostración", "Tarea de ejemplo", ts, uid(), state="Pendiente", weight=1, priority="Media")
    c.execute(
        "INSERT INTO incidents(id, fingerprint, source_name, title, severity, origin, state, lifecycle_state, component_id, app_name, occurrences_count, first_seen, last_seen, detected_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        ("demo-inc1", "demo-fp1", "systemd", "Advertencia demo de ejemplo", "Bajo", "Servicios", "Nuevo", "Histórico", "demo-svc", "systemd-journald.service", 1, ts, ts, ts),
    )
    return True
