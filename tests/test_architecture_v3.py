"""Pruebas de arquitectura modular V3 (rsm_core, rutas v2, persistencia y métricas)."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class TestArchitectureV3(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._orig_env = os.environ.get("RSM_DATA")
        os.environ["RSM_DATA"] = self.tmp.name
        import importlib
        import rsm_core.store as store
        import rsm_core.tracking as tracking

        self._orig_base = store.BASE
        self._orig_db = store.DB
        store.BASE = Path(self.tmp.name)
        store.DB = store.BASE / "map.sqlite3"
        store.init()
        self.store = store
        self.tracking = tracking
        importlib.reload(tracking)

    def tearDown(self):
        self.store.BASE = self._orig_base
        self.store.DB = self._orig_db
        if self._orig_env is None:
            os.environ.pop("RSM_DATA", None)
        else:
            os.environ["RSM_DATA"] = self._orig_env
        self.tmp.cleanup()

    def test_root_and_modular_v2_assets_exist(self):
        self.assertEqual(self.store.ROOT, ROOT)
        expected = [
            "v2/index.html",
            "v2/icon.svg",
            "v2/vendor/lucide.min.js",
            "v2/styles/tokens.css",
            "v2/styles/layout.css",
            "v2/styles/components.css",
            "v2/styles/diagrams.css",
            "v2/styles/panels.css",
            "v2/js/core.js",
            "v2/js/diagrams.js",
            "v2/js/views.js",
            "v2/js/maintenance.js",
            "v2/js/inspector.js",
            "v2/js/errors.js",
            "v2/js/chat.js",
            "v2/js/term.js",
            "v2/js/assistant.js",
            "v2/js/forms.js",
        ]
        for rel in expected:
            self.assertTrue((ROOT / rel).is_file(), f"Falta activo modular: {rel}")


    def test_dedicated_diagram_layout_and_ai_questions_persistence(self):
        with self.store.connect() as c:
            self.tracking.update(
                c,
                "config",
                {
                    "values": {
                        "diagram_layout": {
                            "nodes": {"Vista general": {"Hardware": {"dx": -30, "dy": 15}}},
                            "wires": {"Vista general": {"PC->Hardware": {"ox": -10, "oy": 20}}},
                        },
                        "custom_ai_questions": [
                            {"text": "¿Cuánto consume {nombre}?", "scope": "all"},
                            {"text": "   ", "scope": "all"},
                        ],
                    }
                },
            )

        with self.store.connect() as c:
            raw_cfg = self.store.get(c, "config", {})
            self.assertNotIn("diagram_layout", raw_cfg)
            self.assertNotIn("custom_ai_questions", raw_cfg)

            st = self.tracking.state(c)
            self.assertEqual(
                st["config"]["diagram_layout"]["nodes"]["Vista general"]["Hardware"],
                {"dx": -30, "dy": 15},
            )
            self.assertEqual(len(st["config"]["custom_ai_questions"]), 1)
            self.assertEqual(
                st["config"]["custom_ai_questions"][0]["text"],
                "¿Cuánto consume {nombre}?",
            )

        with self.store.connect() as c:
            with self.assertRaises(ValueError):
                self.tracking.update(c, "config", {"values": {"diagram_layout": "invalido"}})

    def test_metrics_returns_immediate_cpu_sample(self):
        import rsm_core.inventory as inv

        inv._last_cpu = None
        m = inv.metrics()
        self.assertIsInstance(m["CPU"], (int, float))
        self.assertGreaterEqual(m["CPU"], 0.0)
        self.assertIn("RAM", m)


if __name__ == "__main__":
    unittest.main()
