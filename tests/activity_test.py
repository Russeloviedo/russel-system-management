"""Pruebas de inactividad con carpetas y base temporales."""
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
with tempfile.TemporaryDirectory() as temp:
    os.environ["RSM_DATA"] = temp
    from rsm_core import api
    home = Path(temp) / "home"
    folder = home / "Documentos"
    folder.mkdir(parents=True)
    for name in ["calculadora.py", "informe.pdf", ".oculto", "privada.key"]:
        (folder / name).touch()
    (folder / "link.txt").symlink_to(folder / "informe.pdf")
    now = time.time()
    assert len(api.inactive_files(True, home, now, include_recent=True)["rows"]) == 1
    assert len(api.inactive_files(False, home, now, include_recent=True)["rows"]) == 1
    future = now + 31 * 86400
    assert not api.inactive_files(True, home, now + 29 * 86400)["rows"]
    assert [r["name"] for r in api.inactive_files(True, home, future)["rows"]] == ["calculadora.py"]
    assert [r["name"] for r in api.inactive_files(False, home, future)["rows"]] == ["informe.pdf"]
    os.utime(folder / "informe.pdf", (future, now))
    assert not api.inactive_files(False, home, future)["rows"]
    assert api.inactive_files(False, home, future, limit=1)["partial"]
    print("OK separación, plazo, acceso reciente, exclusiones y límite")
