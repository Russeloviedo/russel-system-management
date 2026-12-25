"""Prueba el lanzador real con datos aislados y un navegador sustituto para la captura del enlace efímero."""

import http.client
import json
import os
import socket
import sqlite3
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

import psutil

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as td:
    os.environ.update(RSM_DATA=td, XDG_RUNTIME_DIR=td)
    tmp = Path(td)
    with (
        sqlite3.connect(
            Path.home() / ".local/share/russel-system-map/map.sqlite3"
        ) as live,
        sqlite3.connect(tmp / "map.sqlite3") as test,
    ):
        live.backup(test)
    browser = tmp / "test-browser"
    browser.write_text(
        '#!/usr/bin/python3\nimport os,socket,sys\ns=socket.socket(socket.AF_UNIX);s.connect(os.environ["RSM_DATA"]+"/browser.sock");s.sendall(sys.argv[1].encode())\n'
    )
    browser.chmod(0o700)
    s = socket.socket(socket.AF_UNIX)
    s.bind(td + "/browser.sock")
    s.listen()
    s.settimeout(10)
    os.environ["BROWSER"] = str(browser)
    proc = subprocess.Popen(
        [
            "/usr/bin/python3",
            "-c",
            "from rsm_core import api;api.PORT=19763;api.HOST='127.0.0.1:19763';api.serve()",
        ],
        cwd=root,
    )
    try:
        conn, _ = s.accept()
        ticket = conn.recv(4096).decode().split("#open-")[1]
        conn.close()

        def call(op, key, expected=200, origin="http://127.0.0.1:19763", body={}):
            h = http.client.HTTPConnection("127.0.0.1", 19763, timeout=15)
            h.request(
                "POST",
                "/api/" + op,
                json.dumps(body),
                {"Origin": origin, "X-Map": key, "Content-Type": "application/json"},
            )
            r = h.getresponse()
            res = json.loads(r.read())
            assert r.status == expected, (
                op,
                r.status,
                res.get("error") if type(res) == dict else "",
            )
            h.close()
            return res

        access = call("login", ticket)["access"]
        assert call("status", access) == {"busy": False}, "La apertura inició una revisión"
        call("login", ticket, 403)
        read = json.loads(subprocess.check_output([str(root / "rsm"), "credentials"]))[
            "token"
        ]
        call("state", "", 403)
        call("state", read, 403)
        call("files", read, 403)
        call("save", read, 403)
        call("plan", read, 403)
        call("aiChat", read, 403)
        call("aiModels", read, 403)
        call("aiChat", access, 400, body={"provider":"local","model":"","messages":[]})
        call("entry", read, 403)
        call("projectGuide", read, 403)
        call("export", read, 403)
        call("state", access, 403, "https://example.invalid")
        assert (
            call("context", read, body={"node": "web"})["component"]["name"]
            != ""
        )
        assert call("lookup", read, body={"q": "gemma"})["items"]
        call("files", access, 400, body={"path": "/proc"})
        call("files", access, 400, body={"path": "//proc"})
        assert call("files", access, body={"path": str(root)})["total"] > 0
        print(
            "Autenticación de un solo uso, CLI, contexto, permisos de lectura, rechazo de origen externo y rutas"
        )
        while call("status", access)["busy"]:
            time.sleep(0.25)
        ps = psutil.Process(proc.pid)
        print(
            "Backend MiB",
            round(ps.memory_info().rss / 2**20, 1),
            "CPU reposo %",
            ps.cpu_percent(1),
        )
        for op, body in [
            ("state", {}),
            ("lookup", {"q": "ollama"}),
            ("context", {"node": "desktop"}),
            ("metrics", {}),
        ]:
            durations = []
            for j in range(5):
                a = time.monotonic()
                call(op, access, body=body)
                durations.append(time.monotonic() - a)
            print(op, "mediana ms", round(statistics.median(durations) * 1000, 2))
        call("observe", access)
        call("scan", access)
        call("cancel", access)
        while call("status", access)["busy"]:
            time.sleep(0.25)
        assert call("status", access)["phase"] == "Cancelado"
        print("Cancelación OK")
    finally:
        proc.terminate()
        proc.wait(timeout=10)
