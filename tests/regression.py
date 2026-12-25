"""Pruebas sobre una copia efímera. Ejecutar desde la raíz del proyecto."""

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
tmp = tempfile.TemporaryDirectory()
os.environ["RSM_DATA"] = tmp.name
sys.path.insert(0, str(root))
from rsm_core.api import action, files, query
from rsm_core.inventory import inventory, ollama
from rsm_core.store import BASE, HOME, backup, connect, dump, init, legacy, node, row

init()
legacy_path = Path(sys.argv[1]) if len(sys.argv) > 1 else None
if legacy_path:
    d = json.loads(legacy_path.read_text())
    with connect() as c:
        legacy(c, d)
        legacy(c, d)
        assert c.execute("select count(*) from records").fetchone()[0] == len(d["log"])
        assert c.execute("select count(*) from edges").fetchone()[0] == sum(
            len(n["links"]) for n in d["nodes"]
        )
        assert all(row(c, n["id"]) for n in d["nodes"])
    print("V1 · fichas, bitácora y conexiones sin duplicados")
with (
    connect() as dest,
    sqlite3.connect(
        f"file:{HOME}/.local/share/russel-system-map/map.sqlite3?mode=ro", uri=True
    ) as src,
):
    src.backup(dest)
for p in ("/proc", "/sys", "/dev", "/etc/../home", str(HOME / ".ssh")):
    try:
        files(p, 0)
        raise AssertionError(p)
    except ValueError:
        pass
assert len(files(str(root), 0)["items"]) > 0
link = BASE / "link"
link.symlink_to(root)
try:
    files(str(link), 0)
    raise AssertionError()
except ValueError:
    pass
print("Explorador, rutas bloqueadas y enlaces")


def submit(op, **v):
    return action(op, v)


def getstate():
    return action("state", {})


s = getstate()
assert all(
    any(n["id"] == id for n in s["nodes"])
    for id in ("cpu", "ram", "gpu", "map", "unit:Sistema:ollama.service", "web")
)
assert {m["name"] for m in query("lookup", {"kind": "Modelo"})["items"] if not m.get("missing")} == {m["name"] for m in ollama("tags")["models"]}
assert query("lookup", {"q": "ollama"})["items"]
name = "Prueba de documentación"
id = submit(
    "save",
    values=dict(
        name=name,
        life="Planeado",
        kind="Proyecto",
        why="Probar migración",
        category="Pruebas",
        priority="Alta",
        review="2001-01-01",
    ),
    edges=[["map", "Utiliza", "Manual"]],
)
assert query("context", {"node": id})["component"]["why"] == "Probar migración"
assert query("impact", {"node": "map"})[0]


def progress():
    return next(n for n in getstate()["nodes"] if n["id"] == id).get("percent")


assert progress() == None
for weight, state in [(1, "Completada"), (3, "Pendiente")]:
    key = submit(
        "entry",
        node=id,
        kind="Tarea",
        values=dict(title="Validación", state=state, weight=weight, due="2001-01-01"),
    )
assert progress() == 25
assert any(a["key"] == key for a in getstate()["alerts"])
submit("snooze", node=id, id=key, action="Posponer", until="2090-01-01")
assert not any(a["key"] == key for a in getstate()["alerts"])
submit(
    "entry",
    node=id,
    kind="Tarea",
    id=key,
    values=dict(title="Validación", state="Completada", weight=3),
)
assert progress() == 100
submit(
    "entry",
    node=id,
    kind="Experiencia",
    values={
        "title": "Experiencia",
        "action": "password=testsecret",
        "verified": "Prueba",
    },
)
assert "testsecret" not in dump(query("context", {"node": id}))
submit(
    "entry",
    node=id,
    kind="Sesión",
    values={"title": "Registro resumido", "next": "Probar reinicio"},
)
submit("config", values={"theme": "Oscuro"})
out = subprocess.check_output([str(root / "rsm"), "context", dump({"node": id})])
assert "Registro resumido" in out.decode()
assert len(json.loads(out)["tasks"]) == 2
print("Estado, tareas ponderadas, revisiones, redacción, CLI y proceso nuevo")
for p in ("Día", "Semana", "Mes"):
    assert "Registro resumido" in submit("saveReport", period=p)
data = action("export", {})
submit("save", node=id, values={"name": name, "life": "Eliminado"})
assert query("context", {"node": id})["component"].get("life") == "Eliminado"
submit("restore", **data)
assert query("context", {"node": id})["component"]["life"] == "Planeado"
try:
    submit("restore", **(data | {"edges": [["missing", "no", "test", "test"]]}))
    raise AssertionError()
except (sqlite3.IntegrityError, ValueError):
    pass
assert getstate()["config"]["theme"] == "Oscuro"
with sqlite3.connect(backup()) as b:
    assert b.execute("pragma integrity_check").fetchone()[0] == "ok"
    with sqlite3.connect(BASE / "restored.db") as d:
        b.backup(d)
        assert d.execute("select count(*) from nodes").fetchone()[0] == len(
            data["nodes"]
        )
print("Reportes, exportación, restauración JSON y SQLite, rollback")
# Alta y baja de un lanzador en árbol aislado, sin ejecutar su contenido.
import rsm_core.inventory as inv

real = inv.HOME
inv.HOME = BASE
place = BASE / ".local/share/applications"
place.mkdir(parents=True)
f = place / "rsm-fixture.desktop"
f.write_text(
    "[Desktop Entry]\nName=RSM fixture\nType=Application\nExec=/usr/bin/true\n"
)
fixture = "app:rsm-fixture"
inventory()
with connect() as c:
    assert row(c, fixture)
submit(
    "save",
    node=fixture,
    values={
        "name": "RSM fixture",
        "category": "Manual conservada",
        "why": "Sólo prueba",
    },
)
f.rename(f.with_suffix(".disabled"))
inventory()
with connect() as c:
    assert node(row(c, fixture))["missing"]
f.with_suffix(".disabled").rename(f)
inventory()
with connect() as c:
    n = node(row(c, fixture))
    assert not n.get("missing") and n["category"] == "Manual conservada"
    assert (
        c.execute("pragma integrity_check").fetchone()[0] == "ok"
        and not c.execute("pragma foreign_key_check").fetchall()
    )
print("Alta, baja y reaparición de .desktop desechable. Clasificación conservada")
print("OK")
