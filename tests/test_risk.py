import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class TestRiskEngine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["RSM_DATA"] = self.tmp.name
        from rsm_core import store
        store.BASE = Path(self.tmp.name)
        store.DB = store.BASE / "map.sqlite3"
        store.init()
        self.store = store
        from rsm_core import risk
        self.risk = risk

    def tearDown(self):
        self.tmp.cleanup()

    def _add_node(self, nid, name, kind="Aplicación", source="Lanzador", auto=None, manual=None):
        with self.store.connect() as c:
            c.execute(
                "INSERT INTO nodes(id, name, kind, source, seen, created, auto, manual) VALUES(?,?,?,?,?,?,?,?)",
                (nid, name, kind, source, "2026-12-23T00:00:00", "2026-12-23T00:00:00", json.dumps(auto or {}), json.dumps(manual or {})),
            )

    def _fake_runner(self, mapping):
        def _run(cmd, **kwargs):
            key = " ".join(cmd[:3]) if cmd[0] == "apt-get" else " ".join(cmd[:2])
            if cmd[0] == "dpkg-query":
                key = f"dpkg-query:{cmd[-1]}"
            elif cmd[0] == "dpkg" and cmd[1] == "-S":
                key = f"dpkg-S:{cmd[2]}"
            elif cmd[0] == "apt-cache":
                key = f"rdeps:{cmd[-1]}"
            elif cmd[0] == "apt-get":
                key = f"sim:{cmd[-1]}"
            return mapping.get(key, SimpleNamespace(returncode=1, stdout="", stderr="not found"))
        return _run

    def test_software_updater_is_protected_and_high_risk(self):
        self._add_node("upd", "Software Updater", auto={"category": "Administración", "path": "/usr/bin/update-manager"})
        runner = self._fake_runner({
            "dpkg-S:/usr/bin/update-manager": SimpleNamespace(returncode=0, stdout="update-manager: /usr/bin/update-manager\n", stderr=""),
            "dpkg-query:update-manager": SimpleNamespace(returncode=0, stdout="update-manager\t1:26.04.5\tall\toptional\tno\n", stderr=""),
            "rdeps:update-manager": SimpleNamespace(returncode=0, stdout="update-manager\nReverse Depends:\n  update-notifier\n  ubuntu-desktop-minimal\n", stderr=""),
            "sim:update-manager": SimpleNamespace(returncode=0, stdout="Remv update-manager [1:26.04.5]\nRemv ubuntu-desktop-minimal [1.5]\n", stderr=""),
        })
        with self.store.connect() as c:
            res = self.risk.evaluate_component(c, "upd", run_simulation=True, runner=runner)
        self.assertEqual(res["origin_kind"], "sistema")
        self.assertTrue(res["protected"])
        self.assertEqual(res["risk_level"], "Alto")
        self.assertGreaterEqual(res["risk_score"], 65)

    def test_disks_is_protected_and_not_low_risk(self):
        self._add_node("disks", "Disks", auto={"category": "Productividad", "path": "/usr/bin/gnome-disks"})
        runner = self._fake_runner({
            "dpkg-S:/usr/bin/gnome-disks": SimpleNamespace(returncode=0, stdout="gnome-disk-utility: /usr/bin/gnome-disks\n", stderr=""),
            "dpkg-query:gnome-disk-utility": SimpleNamespace(returncode=0, stdout="gnome-disk-utility\t46.1-2ubuntu2\tamd64\toptional\tno\n", stderr=""),
            "rdeps:gnome-disk-utility": SimpleNamespace(returncode=0, stdout="gnome-disk-utility\nReverse Depends:\n  ubuntu-desktop-minimal\n", stderr=""),
        })
        with self.store.connect() as c:
            res = self.risk.evaluate_component(c, "disks", run_simulation=False, runner=runner)
        self.assertTrue(res["protected"])
        self.assertEqual(res["origin_kind"], "sistema")
        self.assertEqual(res["risk_level"], "Alto")
        self.assertGreaterEqual(res["risk_score"], 65)

    def test_unidentified_component_is_indeterminado(self):
        self._add_node("unk", "App Desconocida", auto={"category": "Otros"})
        runner = self._fake_runner({})
        with self.store.connect() as c:
            res = self.risk.evaluate_component(c, "unk", run_simulation=False, runner=runner)
        self.assertEqual(res["risk_level"], "Indeterminado")
        self.assertEqual(res["verification_status"], "Pendiente")

    def test_user_app_without_simulation_stays_indeterminado(self):
        self._add_node("u1", "MiEditor", auto={"category": "Gráficos", "path": "/usr/bin/mieditor"})
        runner = self._fake_runner({
            "dpkg-S:/usr/bin/mieditor": SimpleNamespace(returncode=0, stdout="mieditor: /usr/bin/mieditor\n", stderr=""),
            "dpkg-query:mieditor": SimpleNamespace(returncode=0, stdout="mieditor\t1.0\tamd64\toptional\tno\n", stderr=""),
            "rdeps:mieditor": SimpleNamespace(returncode=0, stdout="mieditor\nReverse Depends:\n", stderr=""),
        })
        with self.store.connect() as c:
            res = self.risk.evaluate_component(c, "u1", run_simulation=False, runner=runner)
        self.assertEqual(res["origin_kind"], "usuario")
        self.assertEqual(res["risk_level"], "Indeterminado")

    def test_user_app_clean_simulation_is_bajo(self):
        self._add_node("u2", "MiEditor", auto={"category": "Gráficos", "path": "/usr/bin/mieditor"})
        runner = self._fake_runner({
            "dpkg-S:/usr/bin/mieditor": SimpleNamespace(returncode=0, stdout="mieditor: /usr/bin/mieditor\n", stderr=""),
            "dpkg-query:mieditor": SimpleNamespace(returncode=0, stdout="mieditor\t1.0\tamd64\toptional\tno\n", stderr=""),
            "rdeps:mieditor": SimpleNamespace(returncode=0, stdout="mieditor\nReverse Depends:\n", stderr=""),
            "sim:mieditor": SimpleNamespace(returncode=0, stdout="Remv mieditor [1.0]\n", stderr=""),
        })
        with self.store.connect() as c:
            res = self.risk.evaluate_component(c, "u2", run_simulation=True, runner=runner)
        self.assertEqual(res["risk_level"], "Bajo")
        self.assertLess(res["risk_score"], 20)
        self.assertEqual(res["confidence"], "Alta")
        self.assertEqual(res["verification_status"], "Verificado")

    def test_essential_warning_gives_critico(self):
        self._add_node("ess", "CorePkg", auto={"category": "Otros", "package": "corepkg"})
        runner = self._fake_runner({
            "dpkg-query:corepkg": SimpleNamespace(returncode=0, stdout="corepkg\t1.0\tamd64\trequired\tyes\n", stderr=""),
            "rdeps:corepkg": SimpleNamespace(returncode=0, stdout="corepkg\nReverse Depends:\n", stderr=""),
            "sim:corepkg": SimpleNamespace(returncode=1, stdout="WARNING: The following essential packages will be removed.\n", stderr=""),
        })
        with self.store.connect() as c:
            res = self.risk.evaluate_component(c, "ess", run_simulation=True, runner=runner)
        self.assertEqual(res["risk_level"], "Crítico")
        self.assertGreaterEqual(res["risk_score"], 85)

    def test_failed_simulation_prevents_bajo(self):
        self._add_node("u3", "AppRota", auto={"category": "Gráficos", "package": "approta"})
        runner = self._fake_runner({
            "dpkg-query:approta": SimpleNamespace(returncode=0, stdout="approta\t1.0\tamd64\toptional\tno\n", stderr=""),
            "rdeps:approta": SimpleNamespace(returncode=0, stdout="approta\nReverse Depends:\n", stderr=""),
            "sim:approta": SimpleNamespace(returncode=100, stdout="", stderr="E: Unable to lock"),
        })
        with self.store.connect() as c:
            res = self.risk.evaluate_component(c, "u3", run_simulation=True, runner=runner)
        self.assertEqual(res["risk_level"], "Indeterminado")

    def test_manual_protection_persists(self):
        self._add_node("u4", "MiTool", auto={"category": "Desarrollo", "package": "mitool"})
        with self.store.connect() as c:
            res = self.risk.set_protected(c, "u4", True)
        self.assertTrue(res["protected"])
        self.assertTrue(res["manual_protected"])

    def test_failed_rdeps_query_never_returns_bajo(self):
        self._add_node("u5", "AppSinRdeps", auto={"category": "Gráficos", "package": "appnor"})
        runner = self._fake_runner({
            "dpkg-query:appnor": SimpleNamespace(returncode=0, stdout="appnor\t1.0\tamd64\toptional\tno\n", stderr=""),
            "rdeps:appnor": SimpleNamespace(returncode=100, stdout="", stderr="E: Cache corrupta"),
            "sim:appnor": SimpleNamespace(returncode=0, stdout="Remv appnor [1.0]\n", stderr=""),
        })
        with self.store.connect() as c:
            res = self.risk.evaluate_component(c, "u5", run_simulation=True, runner=runner)
        self.assertEqual(res["risk_level"], "Indeterminado")
        self.assertEqual(res["verification_status"], "Incompleto")
        self.assertIn("dependientes inversos APT", res["limitations"])

    def test_simulation_without_target_package_in_remv_is_indeterminado(self):
        self._add_node("u6", "AppFantasma", auto={"category": "Gráficos", "package": "fantasma"})
        runner = self._fake_runner({
            "dpkg-query:fantasma": SimpleNamespace(returncode=0, stdout="fantasma\t1.0\tamd64\toptional\tno\n", stderr=""),
            "rdeps:fantasma": SimpleNamespace(returncode=0, stdout="fantasma\nReverse Depends:\n", stderr=""),
            "sim:fantasma": SimpleNamespace(returncode=0, stdout="0 upgraded, 0 newly installed, 0 to remove.\n", stderr=""),
        })
        with self.store.connect() as c:
            res = self.risk.evaluate_component(c, "u6", run_simulation=True, runner=runner)
        self.assertEqual(res["risk_level"], "Indeterminado")
        self.assertFalse(res["simulation"]["target_confirmed"])

    def test_cache_invalidates_when_new_dependency_edge_added(self):
        self._add_node("u7", "LibLocal", auto={"category": "Desarrollo", "package": "liblocal"})
        self._add_node("proj1", "Proyecto Critico", kind="Proyecto", source="Proyecto")
        runner = self._fake_runner({
            "dpkg-query:liblocal": SimpleNamespace(returncode=0, stdout="liblocal\t1.0\tamd64\toptional\tno\n", stderr=""),
            "rdeps:liblocal": SimpleNamespace(returncode=0, stdout="liblocal\nReverse Depends:\n", stderr=""),
            "sim:liblocal": SimpleNamespace(returncode=0, stdout="Remv liblocal [1.0]\n", stderr=""),
        })
        with self.store.connect() as c:
            r1 = self.risk.evaluate_component(c, "u7", run_simulation=True, runner=runner)
            self.assertEqual(r1["risk_level"], "Bajo")
            c.execute("INSERT INTO edges(a, b, kind, proof) VALUES('proj1', 'u7', 'Usa', 'Manual')")
        with self.store.connect() as c:
            r2 = self.risk.evaluate_component(c, "u7", run_simulation=False, runner=runner)
            self.assertEqual(r2["risk_level"], "Alto")
            self.assertIn("Proyecto Critico", r2["affected_projects"])

    def test_cache_expires_after_max_ttl(self):
        self._add_node("u8", "OldCache", auto={"category": "Desarrollo", "package": "oldpkg"})
        runner = self._fake_runner({
            "dpkg-query:oldpkg": SimpleNamespace(returncode=0, stdout="oldpkg\t1.0\tamd64\toptional\tno\n", stderr=""),
            "rdeps:oldpkg": SimpleNamespace(returncode=0, stdout="oldpkg\nReverse Depends:\n", stderr=""),
            "sim:oldpkg": SimpleNamespace(returncode=0, stdout="Remv oldpkg [1.0]\n", stderr=""),
        })
        with self.store.connect() as c:
            r1 = self.risk.evaluate_component(c, "u8", run_simulation=True, runner=runner)
            self.assertEqual(r1["risk_level"], "Bajo")
            c.execute("UPDATE risk_assessments SET evaluated_at='2020-01-01T00:00:00+00:00' WHERE node_id='u8'")
        with self.store.connect() as c:
            r2 = self.risk.evaluate_component(c, "u8", run_simulation=False, runner=runner)
            self.assertEqual(r2["risk_level"], "Indeterminado")
            self.assertTrue(r2["simulation"].get("pending"))


if __name__ == "__main__":
    unittest.main()
