"""Pruebas aisladas del Centro de errores y diagnóstico automático (Fase 16)."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

TMP_DIR = tempfile.mkdtemp(prefix="rsm-inc-test-")
os.environ["RSM_DATA"] = TMP_DIR

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from rsm_core import incidents
from rsm_core import store


class TestIncidents(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._orig_base = store.BASE
        cls._orig_db = store.DB
        store.BASE = Path(TMP_DIR)
        store.DB = store.BASE / "map.sqlite3"
        store.init()
        with store.connect() as c:
            store.write(
                c,
                "bench-v1",
                "Proyecto Demo V1",
                "Proyecto",
                "Proyecto",
                {"path": "/tmp/demo-bench-v1"},
                {},
            )

    @classmethod
    def tearDownClass(cls):
        store.BASE = cls._orig_base
        store.DB = cls._orig_db

    def test_01_schema_and_integrity(self):
        with store.connect() as c:
            self.assertEqual(c.execute("pragma user_version").fetchone()[0], 3)
            self.assertEqual(c.execute("pragma integrity_check").fetchone()[0], "ok")
            self.assertEqual(len(c.execute("pragma foreign_key_check").fetchall()), 0)

    def test_02_apport_crash_association_no_coredump_and_dedup(self):
        crash_dir = Path(TMP_DIR) / "crash"
        crash_dir.mkdir(exist_ok=True)
        crash_file = crash_dir / "_usr_bin_python3.14.1000.crash"
        crash_file.write_text(
            "ProblemType: Crash\n"
            "Date: Wed Dec 23 21:02:16 2026\n"
            "ExecutablePath: /usr/bin/python3.14\n"
            "ProcCmdline: python3 -c \"sys.path.insert(0, '/tmp/demo-bench-v1')\" token=sk-secret1234567890abcdef\n"
            "ProcCwd: /tmp/demo-rsm\n"
            "Signal: 6\n"
            "Title: python3.14 crashed with SIGABRT in WebKit2::WebView\n"
            "Dependencies: gir1.2-webkit2-4.1 libgtk-3-0 libglib2.0-0\n"
            "CoreDump: AAAA_SECRET_MEMORY_DUMP_DO_NOT_STORE\n",
            encoding="utf-8",
        )
        with store.connect() as c:
            res1 = incidents.scan_incidents(c, crash_dir=crash_dir)
            self.assertGreaterEqual(res1["new"], 1)
            # Re-escaneo no debe duplicar
            res2 = incidents.scan_incidents(c, crash_dir=crash_dir)
            self.assertEqual(res2["new"], 0)

            rows = incidents.list_incidents(c, {"source": "apport_crash"})
            self.assertEqual(len(rows), 1)
            inc = rows[0]
            self.assertEqual(inc["severity"], "Crítico")
            self.assertEqual(inc["signal"], "SIGABRT")
            self.assertEqual(inc["project_id"], "bench-v1")
            self.assertEqual(inc["association_role"], "Script de prueba")
            self.assertNotIn("SECRET_MEMORY_DUMP", inc["evidence"])
            self.assertNotIn("sk-secret1234567890abcdef", inc["evidence"])

    def test_03_solution_memory_and_recurrence(self):
        with store.connect() as c:
            rows = incidents.list_incidents(c, {"source": "apport_crash"})
            inc_id = rows[0]["id"]
            det = incidents.register_solution(
                c,
                inc_id,
                {
                    "diagnosis": "GL context no disponible en OffscreenWindow",
                    "real_cause": "WEBKIT_DISABLE_COMPOSITING_MODE requerido",
                    "procedure": "Usar WEBKIT_DISABLE_COMPOSITING_MODE=1",
                    "result": "Verificado OK",
                },
            )
            self.assertEqual(det["state"], "Solucionado")
            self.assertEqual(len(det["solutions"]), 1)

            # Recurrencia tras estar Solucionado
            outcome = incidents._record_incident(
                c,
                {
                    "occurred_at": "2026-12-23T22:00:00-08:00",
                    "source_name": "apport_crash",
                    "title": det["title"],
                    "executable": "/usr/bin/python3.14",
                    "cmdline": "/tmp/demo-bench-v1",
                    "signal": "SIGABRT",
                    "evidence": "Nueva ocurrencia controlada",
                },
            )
            self.assertEqual(outcome, "recurrent")
            det2 = incidents.incident_detail(c, inc_id)
            self.assertEqual(det2["state"], "Recurrente")
            self.assertEqual(det2["occurrences_count"], 2)
            self.assertEqual(len(det2["solutions"]), 1)

    def test_04_inaccessible_source_handled_gracefully(self):
        with store.connect() as c:
            res = incidents.scan_incidents(c, crash_dir=Path(TMP_DIR) / "no_existe")
            self.assertIn("new", res)
            srcs = {s["name"]: s for s in incidents.summary_data(c)["sources"]}
            self.assertEqual(srcs["apport_crash"]["status"], "No disponible")


if __name__ == "__main__":
    unittest.main()
