"""Prueba de Chrome aislada. Indicar una carpeta temporal que contenga node_modules/puppeteer-core."""

import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
with tempfile.TemporaryDirectory(prefix="rsm-test-") as tmp:
    os.environ["RSM_DATA"] = tmp
    from rsm_core import api

    api.HOST = "127.0.0.1:19764"
    from rsm_core.api import BASE, TOKEN, Handler, ThreadingHTTPServer

    with (
        sqlite3.connect(
            f"file:{Path.home()}/.local/share/russel-system-map/map.sqlite3?mode=ro",
            uri=True,
        ) as src,
        sqlite3.connect(BASE / "map.sqlite3") as dst,
    ):
        src.backup(dst)
        from rsm_core.store import record
        for section in ("Aplicaciones","Aplicaciones","Hardware"):
            record(dst,None,"Inventario","Cambio simulado",section=section)
    server = ThreadingHTTPServer(("127.0.0.1", 19764), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with socket.socket(socket.AF_UNIX) as sock:
        sock.bind(tmp + "/test2.sock")
        sock.listen()

        def handoff():
            c, _ = sock.accept()
            with c:
                c.sendall(TOKEN.encode())

        threading.Thread(target=handoff, daemon=True).start()
        (BASE / "node_modules").symlink_to(Path(sys.argv[1]).resolve() / "node_modules")
        shutil.copy(root / "tests/ui.mjs", BASE / "ui.mjs")
        subprocess.run(["node", str(BASE / "ui.mjs")], check=True)
        if len(sys.argv) > 2:
            dest = Path(sys.argv[2])
            dest.mkdir(exist_ok=True)
            for png in BASE.glob("ui*.png"):
                if png.stem not in ("ui8", "ui9"):
                    shutil.copy(png, dest / png.name)
    server.shutdown()
    server.server_close()
