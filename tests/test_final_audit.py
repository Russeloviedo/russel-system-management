"""Auditoría final de regresión, seguridad, CIE, RCE 2.0, caché, Demo y rendimiento."""

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class TestFinalAudit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._orig_env = os.environ.get("RSM_DATA")
        os.environ["RSM_DATA"] = self.tmp.name
        import rsm_core.store as store
        import rsm_core.api as api
        import rsm_core.context_engine as rce
        import rsm_core.risk as risk
        from rsm_core.rce.collectors.files.inspector import inspect_file

        self._orig_base = store.BASE
        self._orig_db = store.DB
        self._orig_api_base = api.BASE
        self._orig_bwrap = api._BWRAP_OK
        store.BASE = Path(self.tmp.name)
        store.DB = store.BASE / "map.sqlite3"
        api.BASE = store.BASE
        store.init()
        self.store = store
        self.api = api
        self.rce = rce
        self.risk = risk
        self.inspect_file = inspect_file

    def tearDown(self):
        self.store.BASE = self._orig_base
        self.store.DB = self._orig_db
        self.api.BASE = self._orig_api_base
        self.api._BWRAP_OK = self._orig_bwrap
        if self._orig_env is None:
            os.environ.pop("RSM_DATA", None)
        else:
            os.environ["RSM_DATA"] = self._orig_env
        os.environ.pop("RSM_ALLOW_PROJECT_INSPECT", None)
        self.tmp.cleanup()

    def test_sec_01_sandbox_fail_closed_when_bwrap_unavailable(self):
        outside = Path(self.tmp.name) / "externo.txt"
        outside.write_text("INTACTO", encoding="utf-8")
        self.api._BWRAP_OK = False
        r_safe = self.api.action("termExec", {"cmd": "echo hola", "mode": "sandbox"})
        self.assertEqual(r_safe["code"], 126)
        self.assertTrue(r_safe.get("sandbox_disabled"))
        r_ext = self.api.action("termExec", {"cmd": f"rm -f {outside}", "mode": "sandbox"})
        self.assertEqual(r_ext["code"], 126)
        self.assertEqual(outside.read_text(encoding="utf-8"), "INTACTO")

    def test_sec_05_06_10_11_13_privacy_ipv6_compressed_and_prompt_preserved(self):
        with self.store.connect() as c:
            self.store.write(c, "app_s", "App sk-secret9876543210", "Aplicación", "Manual", {}, {"why": "IPv6 ::1 y fe80::1ff:fe23:4567:890a"})
            built = self.rce.build_prompt(
                c,
                "app_s",
                "Analiza token=sk-abc1234567890 sin borrar el prompt",
                depth="completo",
                provider="openai",
            )
        p = built["prompt"]
        self.assertTrue(built["context"]["redact_sensitive"])
        self.assertGreater(len(p), 200)
        self.assertNotIn("sk-secret9876543210", p)
        self.assertNotIn("sk-abc1234567890", p)
        self.assertNotIn("fe80::1ff:fe23:4567:890a", p)
        self.assertIn("[IPV6_OCULTA]", p)
        self.assertIn("[CREDENCIAL_OCULTA]", p)

        # Documento privado fuera de proyecto autorizado -> Nivel 1 solo metadatos
        priv_doc = Path(self.tmp.name) / "diario_privado.md"
        priv_doc.write_text("# Secreto\nContenido privado que no debe leerse\n", encoding="utf-8")
        doc_res = self.inspect_file(str(priv_doc))
        self.assertEqual(doc_res["inspection_status"], "metadata_only")
        self.assertFalse(any("Secreto" in f["value"] for f in doc_res["findings"]))

    def test_cie_01_to_11_profiles_and_sensor_relevance_no_gpu_leak(self):
        with self.store.connect() as c:
            self.store.write(c, "gpu", "Radeon Pro W7500", "Hardware", "Hardware", {"driver": "amdgpu"}, {})
            self.store.write(c, "sensor:k10temp", "k10temp", "Sensor", "hwmon", {}, {})
            self.store.write(c, "usb:mouse", "Logitech USB Mouse", "Hardware", "lsusb", {"bus": "usb"}, {})
            self.store.write(c, "net:tailscale0", "tailscale0", "Red", "Red", {"desc": "Tailscale VPN"}, {})
            self.store.write(c, "ollama", "Ollama", "Motor IA", "Ollama", {}, {})
            self.store.write(c, "app:vlc", "VLC Media Player", "Aplicación", "dpkg", {"package": "vlc"}, {})

            q_sen = self.rce.generate_questions(c, "sensor:k10temp")
            self.assertEqual(q_sen["component_intelligence"]["profile"], "sensor_hardware")
            self.assertFalse(any("GPU" in f["title"] or "Procesador" in f["title"] for f in q_sen["component_intelligence"]["findings"]))

            self.assertEqual(self.rce.generate_questions(c, "usb:mouse")["component_intelligence"]["profile"], "usb_peripheral")
            self.assertEqual(self.rce.generate_questions(c, "net:tailscale0")["component_intelligence"]["profile"], "net_vpn")
            self.assertEqual(self.rce.generate_questions(c, "ollama")["component_intelligence"]["profile"], "ai_engine")
            self.assertEqual(self.rce.generate_questions(c, "app:vlc")["component_intelligence"]["profile"], "app_multimedia")
            self.assertEqual(self.rce.generate_questions(c, {"id": "Hardware", "label": "Hardware"})["component_intelligence"]["profile"], "cat_hardware")
            self.assertEqual(self.rce.generate_questions(c, {"id": "a.html", "label": "a.html", "page": "Archivos"})["component_intelligence"]["profile"], "file_html")
            self.assertEqual(self.rce.generate_questions(c, {"id": "a.css", "label": "a.css", "page": "Archivos"})["component_intelligence"]["profile"], "file_css")
            self.assertEqual(self.rce.generate_questions(c, {"id": "a.deb", "label": "a.deb", "page": "Archivos"})["component_intelligence"]["profile"], "file_executable")
            self.assertEqual(self.rce.generate_questions(c, {"id": "a.service", "label": "a.service", "page": "Archivos"})["component_intelligence"]["profile"], "file_service")

            # Archivo .env bloqueado -> relevance.visible False y sin hallazgos ajenos
            env_f = Path(self.tmp.name) / ".env"
            env_f.write_text("KEY=123\n", encoding="utf-8")
            q_env = self.rce.generate_questions(c, {"id": str(env_f), "label": ".env", "page": "Archivos", "action": "file", "path": str(env_f)})
            self.assertFalse(q_env["component_intelligence"]["relevance"]["visible"])
            self.assertEqual(q_env["component_intelligence"]["findings"], [])

    def test_rce_01_02_03_real_inventory_params_quant_and_vram(self):
        with self.store.connect() as c:
            self.store.write(c, "gpu", "GPU Demo", "Hardware", "Hardware", {"vram": 12}, {})
            self.store.write(c, "model:q7", "qwen2.5:7b", "Modelo", "Ollama", {"params": "7.6B", "quant": "Q4_K_M", "size": 4.2}, {})
            built = self.rce.build_prompt(c, "model:q7", "¿Cabe este modelo?", depth="completo")
        self.assertIn("7.6B", built["prompt"])
        self.assertIn("Q4_K_M", built["prompt"])

    def test_file_01_02_js_comment_ignored_and_truncated_py(self):
        js_f = Path(self.tmp.name) / "commented.js"
        js_f.write_text("// import fake from 'evil-pkg';\n/* require('bad') */\nfunction ok(){ return 1; }\n", encoding="utf-8")
        res_js = self.inspect_file(str(js_f), authorized_roots=[Path(self.tmp.name)])
        self.assertFalse(any("evil-pkg" in f["value"] or "bad" in f["value"] for f in res_js["findings"]))

        big_py = Path(self.tmp.name) / "huge.py"
        big_py.write_text(("x = 1\n" * 87381) + "(\n" + ("y = 2\n" * 100), encoding="utf-8")
        res_py = self.inspect_file(str(big_py), authorized_roots=[Path(self.tmp.name)])
        self.assertFalse(res_py.get("syntax_error"))
        self.assertTrue(any(f["id"] == "file_truncated" for f in res_py["findings"]))

    def test_cache_01_02_provider_and_file_invalidation(self):
        os.environ["RSM_ALLOW_PROJECT_INSPECT"] = "1"
        py_f = Path(self.tmp.name) / "mod.py"
        py_f.write_text("import json\n", encoding="utf-8")
        with self.store.connect() as c:
            self.store.write(c, "proj", "P", "Proyecto", "Proyecto", {"path": self.tmp.name}, {})
            p_ol = self.rce.build_prompt(c, {"id": str(py_f), "label": "mod.py", "page": "Archivos", "action": "file", "path": str(py_f)}, "Analiza", provider="ollama")
            p_oa = self.rce.build_prompt(c, {"id": str(py_f), "label": "mod.py", "page": "Archivos", "action": "file", "path": str(py_f)}, "Analiza", provider="openai")
            self.assertFalse(p_ol["context"]["provider"]["is_external"])
            self.assertTrue(p_oa["context"]["provider"]["is_external"])

            time.sleep(0.02)
            py_f.write_text("import pathlib\n", encoding="utf-8")
            p_new = self.rce.build_prompt(c, {"id": str(py_f), "label": "mod.py", "page": "Archivos", "action": "file", "path": str(py_f)}, "Analiza", provider="ollama")
        self.assertIn("pathlib", p_new["prompt"])

    def test_demo_01_02_completely_isolated_from_real_metrics(self):
        with self.store.connect() as c:
            self.store.seed_demo(c)
            ctx = self.rce.collect_context(c, "cpu", depth="completo", question="temperatura y uso", demo=True)
        self.assertTrue(ctx["demo"])
        self.assertTrue(all("Demo" in e["fuente"] or "RSM" in e["fuente"] or "RCE" in e["fuente"] for e in ctx["evidences"]))
        self.assertFalse(any("psutil" in e["fuente"] or "sysfs" in e["fuente"] for e in ctx["evidences"]))


    def test_public_beta_external_ai_blocked_by_default(self):
        with self.assertRaises(ValueError):
            self.api.action("aiChat", {"provider": "openai", "model": "gpt-4o", "messages": [{"role": "user", "content": "hola"}]})

if __name__ == "__main__":
    unittest.main()
