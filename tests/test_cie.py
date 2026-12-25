"""Pruebas obligatorias de Component Intelligence Engine (CIE) y analizadores seguros de archivos."""

import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class TestCIEAndFileAnalyzers(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._orig_env = os.environ.get("RSM_DATA")
        os.environ["RSM_DATA"] = self.tmp.name
        import rsm_core.store as store
        import rsm_core.context_engine as rce
        from rsm_core.rce.collectors.files.inspector import inspect_file

        self._orig_base = store.BASE
        self._orig_db = store.DB
        store.BASE = Path(self.tmp.name)
        store.DB = store.BASE / "map.sqlite3"
        store.init()
        self.store = store
        self.rce = rce
        self.inspect_file = inspect_file

    def tearDown(self):
        self.store.BASE = self._orig_base
        self.store.DB = self._orig_db
        if self._orig_env is None:
            os.environ.pop("RSM_DATA", None)
        else:
            os.environ["RSM_DATA"] = self._orig_env
        os.environ.pop("RSM_ALLOW_PROJECT_INSPECT", None)
        self.tmp.cleanup()

    def test_file_analyzers_python_valid_and_invalid_without_modifying_mtime(self):
        py_ok = Path(self.tmp.name) / "app.py"
        py_ok.write_text("import json\ndef run():\n    return 1\n", encoding="utf-8")
        mtime_before = py_ok.stat().st_mtime_ns

        auth = [Path(self.tmp.name)]
        res_ok = self.inspect_file(str(py_ok), authorized_roots=auth)
        self.assertEqual(res_ok["inspection_status"], "verified")
        self.assertTrue(any("json" in f["value"] for f in res_ok["findings"]))
        self.assertEqual(py_ok.stat().st_mtime_ns, mtime_before)

        py_bad = Path(self.tmp.name) / "broken.py"
        py_bad.write_text("def broken(:\n", encoding="utf-8")
        res_bad = self.inspect_file(str(py_bad), authorized_roots=auth)
        self.assertTrue(res_bad.get("syntax_error"))

    def test_file_analyzers_js_html_css_shell_config_doc_log(self):
        auth = [Path(self.tmp.name)]
        js_f = Path(self.tmp.name) / "mod.js"
        js_f.write_text("import x from './x.js';\nfunction init(){ document.getElementById('a'); }\n", encoding="utf-8")
        self.assertEqual(self.inspect_file(str(js_f), authorized_roots=auth)["inspection_status"], "partial")

        sh_f = Path(self.tmp.name) / "deploy.sh"
        sh_f.write_text("#!/bin/bash\nsudo systemctl restart demo\nrm -rf /tmp/x\n", encoding="utf-8")
        sh_res = self.inspect_file(str(sh_f), authorized_roots=auth)
        self.assertIn("sudo", sh_res.get("sensitive_cmds", []))

        yml_evil = Path(self.tmp.name) / "evil.yaml"
        yml_evil.write_text("cmd: !!python/object/apply:os.system ['id']\n", encoding="utf-8")
        self.assertEqual(self.inspect_file(str(yml_evil), authorized_roots=auth)["inspection_status"], "blocked")

        log_f = Path(self.tmp.name) / "app.log"
        log_f.write_text("INFO ok\nERROR fallo token=sk-secret12345678\nWARN lento\n", encoding="utf-8")
        log_res = self.inspect_file(str(log_f), authorized_roots=auth)
        self.assertTrue(any("1 error" in f["value"] for f in log_res["findings"]))

    def test_sqlite_valid_wal_active_and_non_sqlite_db(self):
        auth = [Path(self.tmp.name)]
        db_ok = Path(self.tmp.name) / "datos.sqlite3"
        with sqlite3.connect(db_ok) as conn:
            conn.execute("CREATE TABLE items(id INTEGER PRIMARY KEY, name TEXT)")
        res_ok = self.inspect_file(str(db_ok), authorized_roots=auth)
        self.assertEqual(res_ok["inspection_status"], "verified")
        self.assertTrue(any("items" in f["value"] for f in res_ok["findings"]))

        wal_f = Path(str(db_ok) + "-wal")
        wal_f.write_bytes(b"WALDATA")
        res_wal = self.inspect_file(str(db_ok), authorized_roots=auth)
        self.assertTrue(res_wal.get("has_active_wal"))
        self.assertEqual(res_wal["inspection_status"], "metadata_only")

        fake_db = Path(self.tmp.name) / "fake.db"
        fake_db.write_text("NOT_SQLITE", encoding="utf-8")
        self.assertEqual(self.inspect_file(str(fake_db), authorized_roots=auth)["inspection_status"], "unsupported")

    def test_security_blocks_symlinks_hardlinks_env_and_sensitive_paths(self):
        env_f = Path(self.tmp.name) / ".env"
        env_f.write_text("SECRET=123\n", encoding="utf-8")
        self.assertEqual(self.inspect_file(str(env_f))["inspection_status"], "blocked")

        target = Path(self.tmp.name) / "real.txt"
        target.write_text("hola", encoding="utf-8")
        sym = Path(self.tmp.name) / "sym.txt"
        sym.symlink_to(target)
        self.assertEqual(self.inspect_file(str(sym))["inspection_status"], "blocked")

        hard = Path(self.tmp.name) / "hard.txt"
        os.link(target, hard)
        self.assertEqual(self.inspect_file(str(hard))["inspection_status"], "blocked")

        self.assertEqual(self.inspect_file("/etc/shadow")["inspection_status"], "blocked")

    def test_cie_schema_version_relevance_and_adaptive_evidence_references(self):
        os.environ["RSM_ALLOW_PROJECT_INSPECT"] = "1"
        py_f = Path(self.tmp.name) / "broken_mod.py"
        py_f.write_text("def bad(:\n", encoding="utf-8")
        with self.store.connect() as c:
            self.store.write(c, "proj_auth", "Proyecto Auth", "Proyecto", "Proyecto", {"path": self.tmp.name}, {})
            res = self.rce.generate_questions(c, {"id": str(py_f), "label": "broken_mod.py", "page": "Archivos", "action": "file", "path": str(py_f)})
        self.assertEqual(res["schema_version"], 1)
        ci = res["component_intelligence"]
        self.assertTrue(ci["relevance"]["visible"])
        self.assertLessEqual(len(ci["findings"]), 4)
        adapt = [q for q in ci["questions"] if q["adaptive"]]
        self.assertTrue(any("file_syntax" in q.get("trigger_evidences", []) for q in adapt))

    def test_specialization_differentiates_profiles(self):
        with self.store.connect() as c:
            self.store.seed_demo(c)
            q_cpu = self.rce.generate_questions(c, "cpu")
            q_gpu = self.rce.generate_questions(c, "gpu")
            q_ram = self.rce.generate_questions(c, "ram")
            q_nvme = self.rce.generate_questions(c, "disk:nvme0n1")
            q_eth = self.rce.generate_questions(c, "net:eth0")
        profiles = {
            q_cpu["component_intelligence"]["profile"],
            q_gpu["component_intelligence"]["profile"],
            q_ram["component_intelligence"]["profile"],
            q_nvme["component_intelligence"]["profile"],
            q_eth["component_intelligence"]["profile"],
        }
        self.assertEqual(len(profiles), 5)


if __name__ == "__main__":
    unittest.main()
