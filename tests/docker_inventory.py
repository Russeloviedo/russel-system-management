"""Motor local simulado. No necesita Docker ni cambia la instalación."""
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

tmp = tempfile.TemporaryDirectory()
os.environ["RSM_DATA"] = tmp.name
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import rsm_core.inventory as inv
from rsm_core.store import init, connect, row, node, put
from rsm_core.api import action

init()
with connect() as c:
    put(c,"sync",{"time":"2026-01-01"})
data = {
    "/version":{"Version":"1.0"},
    "/containers/json?all=1":[{"Id":"abc","Names":["/demo"],"Image":"test","ImageID":"xyz","State":"running"}],
    "/images/json":[{"Id":"xyz","RepoTags":["test"],"Size":512}],
    "/networks":[{"Id":"bridge","Name":"local"}],
    "/volumes":{"Volumes":[{"Name":"demo"}]},
}
def fake(add):
    add("dummy","Demo","Sistema","Simulado")

def notices():
    return [n for n in action("state",{})["notices"] if n["section"]=="Docker"]

with patch.multiple(inv,hardware=fake,projects=fake,apps=fake,models=fake,packages=fake,services=fake), patch.object(Path,"is_socket",return_value=True),patch.object(inv,"docker_get",side_effect=lambda p,k:data[k]):
    inv.inventory()
    assert not inv.job.get("error"),inv.job
    with connect() as c:
        assert c.execute("select count(*) from nodes where source='Docker'").fetchone()[0]==5
        assert c.execute("select count(*) from edges where a='docker:Contenedor:abc' and b='docker:Imagen:xyz'").fetchone()[0]
    ids=[n["id"] for n in notices()]
    assert ids
    inv.inventory()
    assert [n["id"] for n in notices()]==ids
    action("ackInventory",{"ids":ids})
    assert not notices()
    with patch.object(inv,"docker_get",side_effect=PermissionError):
        inv.inventory()
        assert not notices()
    data["/containers/json?all=1"]=[]
    inv.inventory()
    assert len(notices())==1 and "Ya no detectado" in notices()[0]["title"]
    with connect() as c:
        assert node(row(c,"docker:Contenedor:abc"))["missing"]
        assert c.execute("select count(*) from records where json_extract(body,'$.seenAt') is not null").fetchone()[0]==len(ids)
print("Docker simulado, relaciones, lectura, deduplicación, permisos y retirada OK")
