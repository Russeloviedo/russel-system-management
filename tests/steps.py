"""Plan colaborativo y migración entre dos bases desechables."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
tmp = tempfile.TemporaryDirectory()
os.environ["RSM_DATA"] = tmp.name
from rsm_core.store import init, connect, write

init()
with connect() as c:
    write(c, "map", "Mapa", "Proyecto", "Manual", {})
    write(c, "otro", "Otro", "Proyecto", "Manual", {})


def cli(op, data, ok=True):
    result = subprocess.run([str(root / "rsm"), op, "-"], text=True,
                            input=json.dumps(data), capture_output=True)
    assert (result.returncode == 0) == ok, result.stderr
    return json.loads(result.stdout) if ok else None


payload = dict(node="map", origin="Asistente", steps=[
    dict(ref="a", title="Preparar", instructions="Guardar copia", weight=2),
    dict(ref="b", title="Verificar", step=2)])
ids = cli("plan", payload)
assert ids == cli("plan", payload)
task = dict(node="map", id=ids[0], state="Completada", result="Correcto", origin="IA")
cli("task", dict(task, revision=1))
cli("task", dict(task, revision=1, state="Pendiente"), False)
cli("task", dict(task, node="otro"), False)
cli("plan", dict(node="map", steps=[dict(title="No guardar"),dict(state="Inválida")]), False)
tasks = cli("tasks", {"node":"map"})
assert len(tasks)==2
a = next(x for x in tasks if x["id"] == ids[0])
assert a["weight"]==2 and a["finished"] and a["instructions"]=="Guardar copia"
cli("task",dict(task, state="Pendiente", origin="Manual"))
assert "Guardar copia" in cli("guide",{"node":"map"})
file = Path(tmp.name)/"inventario.json"
file.write_text(json.dumps(cli("export",{})))
with tempfile.TemporaryDirectory() as other:
    os.environ["RSM_DATA"] = other
    subprocess.run([str(root/"rsm"),"import",str(file)],check=True,capture_output=True)
    assert len(cli("tasks",{"node":"map"}))==2
    guide=cli("guide",{"node":"map"})
    assert "Completada" in guide and "Pendiente" in guide and "Guardar copia" in guide
    assert cli("check",{})["foreignKeys"]==0
print("Plan, reintentos, revisiones, reapertura, historial y migración OK")
