"""Pruebas obligatorias de Russel Context Engine (RCE)."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class TestRusselContextEngine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._orig_env = os.environ.get("RSM_DATA")
        os.environ["RSM_DATA"] = self.tmp.name
        import rsm_core.store as store
        import rsm_core.context_engine as rce

        self._orig_base = store.BASE
        self._orig_db = store.DB
        store.BASE = Path(self.tmp.name)
        store.DB = store.BASE / "map.sqlite3"
        store.init()
        self.store = store
        self.rce = rce

        with store.connect() as c:
            store.write(c, "map", "Mi computadora", "Sistema", "Sistema", {"os": "Ubuntu 24.04"}, {})
            store.write(c, "cpu", "Intel Core i7-12700", "Hardware", "Hardware", {"model": "i7-12700", "desc": "12 cores"}, {})
            store.write(c, "gpu", "NVIDIA RTX 3060", "Hardware", "Hardware", {"model": "RTX 3060", "desc": "12 GiB VRAM"}, {})
            store.write(c, "ram", "Memoria RAM 32 GiB", "Hardware", "Hardware", {"capacity": "32 GiB"}, {})
            store.write(c, "ufw", "UFW Firewall", "Seguridad", "dpkg", {"package": "ufw", "version": "0.36"}, {})
            store.write(c, "model:qwen-coder", "qwen2.5-coder:7b", "Modelo", "Ollama", {"version": "7b"}, {})
            store.write(c, "misterio", "Componente X", "Otro", "Manual", {}, {})
            store.put(c, "custom_ai_questions", [
                {"text": "¿Cuánto tarda {nombre} ({subcategoria})?", "scope": "category:Hardware"},
            ])

    def tearDown(self):
        self.store.BASE = self._orig_base
        self.store.DB = self._orig_db
        if self._orig_env is None:
            os.environ.pop("RSM_DATA", None)
        else:
            os.environ["RSM_DATA"] = self._orig_env
        self.tmp.cleanup()

    def test_different_components_same_section_get_specific_questions(self):
        with self.store.connect() as c:
            q_cpu = self.rce.generate_questions(c, "cpu")
            q_gpu = self.rce.generate_questions(c, "gpu")
        self.assertEqual(q_cpu["classification"]["subcategory"], "Procesador")
        self.assertEqual(q_gpu["classification"]["subcategory"], "GPU")
        texts_cpu = {q["text"] for q in q_cpu["questions"]}
        texts_gpu = {q["text"] for q in q_gpu["questions"]}
        self.assertNotEqual(texts_cpu, texts_gpu)
        self.assertTrue(any("VRAM" in t for t in texts_gpu))
        self.assertTrue(any("núcleos" in t or "CPU" in t for t in texts_cpu))

    def test_unknown_component_marked_provisional_without_inventing(self):
        with self.store.connect() as c:
            res = self.rce.generate_questions(c, "misterio")
        self.assertTrue(res["classification"]["provisional"])
        self.assertEqual(res["classification"]["category"], "Desconocido")
        self.assertTrue(any("provisional" in q["text"].lower() or "comprobaciones" in q["text"].lower() for q in res["questions"]))

    def test_historical_vs_active_incidents_and_adaptive_questions(self):
        ts = self.store.now()
        with self.store.connect() as c:
            c.execute(
                "INSERT INTO incidents(id, fingerprint, source_name, title, severity, origin, state, lifecycle_state, component_id, app_name, occurrences_count, first_seen, last_seen, detected_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                ("inc1", "fp1", "systemd", "Fallo activo UFW", "Alto", "Seguridad", "Nuevo", "Activo", "ufw", "ufw", 2, ts, ts, ts),
            )
            res = self.rce.generate_questions(c, "ufw")
        self.assertTrue(any(q["adaptive"] and "incidente" in q["text"].lower() for q in res["questions"]))

    def test_custom_questions_and_dynamic_variables_preserved(self):
        with self.store.connect() as c:
            res = self.rce.generate_questions(c, "gpu")
        custom = [q for q in res["questions"] if q["custom"]]
        self.assertEqual(len(custom), 1)
        self.assertIn("NVIDIA RTX 3060", custom[0]["text"])
        self.assertIn("GPU", custom[0]["text"])

    def test_secrets_excluded_and_prompt_structure_complete(self):
        with self.store.connect() as c:
            self.store.write(c, "proj1", "MiApp", "Proyecto", "Proyecto", {"path": "/home/testuser/MiApp"}, {"why": "Usa token sk-1234567890abcdef"})
            built = self.rce.build_prompt(c, "proj1", "¿Cómo va el proyecto?", depth="completo", redact_sensitive=True)
        self.assertNotIn("sk-1234567890abcdef", built["prompt"])
        self.assertTrue("[dato sensible omitido]" in built["prompt"] or "[CREDENCIAL_OCULTA]" in built["prompt"])
        self.assertIn("INSTRUCCIONES DE SEGURIDAD:", built["prompt"])
        self.assertIn("FORMATO DE RESPUESTA:", built["prompt"])
        self.assertIn("LIMITACIONES DE LA INFORMACIÓN:", built["prompt"])

    def test_works_offline_and_with_different_hardware_inventories(self):
        with self.store.connect() as c:
            # Simular equipo sin GPU dedicada (solo CPU AMD y 8 GiB RAM)
            self.store.write(c, "cpu", "AMD Ryzen 5 5600G", "Hardware", "Hardware", {"model": "5600G"}, {})
            c.execute("DELETE FROM nodes WHERE id='gpu'")
            built = self.rce.build_prompt(c, "model:qwen-coder", "¿Puedo correr este modelo en mi equipo?", depth="completo")
        self.assertIn("AMD Ryzen 5 5600G", built["prompt"])
        self.assertNotIn("NVIDIA RTX 3060", built["prompt"])

    def test_twelve_icon_profiles_each_have_five_specific_questions(self):
        icons = [
            ("monitor", "Mi computadora"),
            ("cpu", "Procesador"),
            ("memory-stick", "RAM"),
            ("hard-drive", "NVMe0"),
            ("wifi", "eth0"),
            ("container", "Docker"),
            ("app-window", "Firefox"),
            ("settings", "ssh.service"),
            ("folder-git-2", "MiProyecto"),
            ("folder", "Subrama"),
            ("file-text", "script.py"),
            ("brain", "llama3"),
        ]
        seen_sets = []
        with self.store.connect() as c:
            for ic, lbl in icons:
                res = self.rce.generate_questions(c, {"id": lbl, "label": lbl, "icon": ic})
                non_custom = [q["text"] for q in res["questions"] if not q["custom"]]
                self.assertGreaterEqual(len(non_custom), 5, f"Menos de 5 preguntas para icono {ic}")
                seen_sets.append(frozenset(non_custom))
        self.assertEqual(len(set(seen_sets)), len(icons))


if __name__ == "__main__":
    unittest.main()
