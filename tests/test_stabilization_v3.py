"""Suite de regresión integral para la estabilización de Russel System Map V3."""

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class TestStabilizationV3(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._orig_env = os.environ.get("RSM_DATA")
        os.environ["RSM_DATA"] = self.tmp.name
        import importlib
        import rsm_core.store as store
        import rsm_core.tracking as tracking
        import rsm_core.api as api

        self._orig_base = store.BASE
        self._orig_db = store.DB
        self._orig_api_base = api.BASE
        store.BASE = Path(self.tmp.name)
        store.DB = store.BASE / "map.sqlite3"
        api.BASE = store.BASE
        store.init()
        self.store = store
        self.tracking = tracking
        self.api = api
        importlib.reload(tracking)

    def tearDown(self):
        self.store.BASE = self._orig_base
        self.store.DB = self._orig_db
        self.api.BASE = self._orig_api_base
        if self._orig_env is None:
            os.environ.pop("RSM_DATA", None)
        else:
            os.environ["RSM_DATA"] = self._orig_env
        self.tmp.cleanup()

    def test_incidents_crud_no_nameerror(self):
        with self.store.connect() as c:
            self.store.write(c, "p1", "Proyecto Test", "Proyecto", "Proyecto", {"path": self.tmp.name}, {})
        d = self.api.action("incidentCreate", {
            "title": "Fallo controlado",
            "severity": "Alto",
            "origin": "Proyectos",
            "component_id": "p1",
            "human_desc": "Error de prueba",
        })
        self.assertEqual(d["source_name"], "manual")
        self.assertEqual(d["lifecycle_state"], "Activo")
        d2 = self.api.action("incidentEdit", {"id": d["id"], "title": "Fallo editado", "severity": "Crítico"})
        self.assertEqual(d2["title"], "Fallo editado")
        self.assertEqual(d2["severity"], "Crítico")
        self.assertTrue(self.api.action("incidentDelete", {"id": d["id"]}))

    def test_terminal_sandbox_isolation_and_real_confirm(self):
        outside = Path(self.tmp.name) / "protegido.txt"
        outside.write_text("NO_TOCAR", encoding="utf-8")

        r1 = self.api.action("termExec", {"cmd": f"rm -f {outside}", "mode": "edu"})
        self.assertEqual(r1["code"], 126)
        self.assertEqual(outside.read_text(encoding="utf-8"), "NO_TOCAR")

        r2 = self.api.action("termExec", {"cmd": f"cd {self.tmp.name} && pwd", "mode": "sandbox"})
        sb_root = (Path(self.tmp.name) / "term_sandbox").resolve()
        self.assertTrue(r2["code"] == 126 or Path(r2["cwd"]).resolve().is_relative_to(sb_root))

        r3 = self.api.action("termExec", {"cmd": "sudo id", "mode": "edu"})
        self.assertEqual(r3["code"], 126)

        r4 = self.api.action("termExec", {"cmd": "echo ok > nota.txt && cat nota.txt", "mode": "edu"})
        if self.api._BWRAP_OK:
            self.assertEqual(r4["code"], 0)
            self.assertIn("ok", r4["out"])
        else:
            # Fail-closed sin Bubblewrap: no ejecuta Bash sin aislamiento real
            self.assertEqual(r4["code"], 126)
            self.assertTrue(r4.get("sandbox_disabled"))

        r5 = self.api.action("termExec", {"cmd": "rm -rf /tmp/prueba_peligrosa", "mode": "real"})
        self.assertTrue(r5.get("needs_confirm"))

    def test_full_v3_export_restore_and_secret_exclusion(self):
        with self.store.connect() as c:
            self.store.write(c, "map", "Mi computadora", "Sistema", "Sistema", {}, {})
            self.store.write(c, "app1", "App1", "Aplicación", "dpkg", {"package": "app1"}, {})
            self.store.put(c, "openai_api_key", "sk-secret-do-not-export")
        self.api.action("incidentCreate", {"title": "Incidente V3", "severity": "Medio", "component_id": "app1"})
        with self.store.connect() as c:
            exp = self.store.export(c)
        self.assertEqual(exp["schema"], 3)
        self.assertEqual(len(exp["incidents"]), 1)
        self.assertFalse(any("openai_api_key" in str(r[0]) for r in exp["prefs"]))

        with self.store.connect() as c:
            c.execute("begin immediate")
            n = self.store.restore(c, exp)
            self.assertEqual(n, 2)
            self.assertEqual(c.execute("select count(*) from incidents").fetchone()[0], 1)
            self.assertEqual(c.execute("pragma foreign_key_check").fetchall(), [])

    def test_preference_migration_idempotent_on_theme_change(self):
        with self.store.connect() as c:
            self.store.put(c, "config", {
                "theme": "light",
                "diagram_layout": {"nodes": {"Vista general": {"n1": {"dx": 10, "dy": 20}}}, "wires": {}},
                "custom_ai_questions": [{"text": "¿Uso de {nombre}?", "scope": "all"}],
            })
        with self.store.connect() as c:
            self.tracking.update(c, "config", {"values": {"theme": "dark"}})
        with self.store.connect() as c:
            self.assertFalse(self.tracking.migrate_preferences(c))
            st = self.tracking.state(c)
            self.assertEqual(st["config"]["theme"], "dark")
            self.assertEqual(st["config"]["diagram_layout"]["nodes"]["Vista general"]["n1"], {"dx": 10, "dy": 20})
            self.assertEqual(st["config"]["custom_ai_questions"][0]["text"], "¿Uso de {nombre}?")

    def test_demo_seed_and_incidents_performance(self):
        from rsm_core import incidents
        with self.store.connect() as c:
            self.assertTrue(self.store.seed_demo(c))
            self.assertFalse(self.store.seed_demo(c))
            ts = self.store.now()
            for i in range(500):
                c.execute(
                    "INSERT INTO incidents(id, fingerprint, source_name, title, severity, origin, state, lifecycle_state, app_name, occurrences_count, first_seen, last_seen, detected_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (f"i{i}", f"fp{i}", "journalctl_system", f"Evento {i}", "Bajo", "Servicios", "Nuevo", "Histórico", "systemd", 1, ts, ts, ts),
                )
        t0 = time.monotonic()
        with self.store.connect() as c:
            s = incidents.summary_data(c)
            lst = incidents.list_incidents(c)
        elapsed_ms = (time.monotonic() - t0) * 1000.0
        self.assertGreaterEqual(len(lst), 200)
        self.assertEqual(s["counts"]["historical"], 501)
        self.assertLess(elapsed_ms, 500.0)


if __name__ == "__main__":
    unittest.main()
