"""Comprobación aislada de familias y detección local."""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
with tempfile.TemporaryDirectory() as tmp:
    os.environ["RSM_DATA"] = tmp
    from rsm_core import inventory
    from rsm_core import store
    from rsm_core.tracking import update

    store.init()
    inventory.HOME = Path(tmp)
    root = inventory.HOME / "Work"
    for name in ("Delta-tool", "backup", "plain", "ambiguous"):
        path = root / name
        path.mkdir(parents=True)
        if name != "plain":
            (path / "pyproject.toml").touch()
        if name != "ambiguous" and name != "plain":
            (path / ".git").mkdir()
    with store.connect() as c:
        update(c, "config", {"values":{"projectRoots":str(root),"projectFamilies":["Delta"]}})
    inventory.observe_workspaces()
    inventory.observe_workspaces()
    with store.connect() as c:
        nodes = {r["name"]:store.node(r) for r in c.execute("select * from nodes where id like 'workspace:%'")}
        assert set(nodes) == {"Delta-tool","ambiguous"}
        assert nodes["ambiguous"]["candidate"] and nodes["Delta-tool"]["family"]=="Delta"
        key = nodes["Delta-tool"]["id"]
        update(c,"save",{"node":key,"values":{"name":"Delta-tool","family":"Otra"}})
    with store.connect() as c:
        assert store.node(store.row(c,key))["family"]=="Otra"
        assert not c.execute("pragma foreign_key_check").fetchall()
    print("OK · descubrimiento, exclusiones, revisión, deduplicación y asignación manual")
