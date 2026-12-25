import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class TestIncidentsDiagnosticV3(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["RSM_DATA"] = self.tmp.name
        from rsm_core import store
        store.BASE = Path(self.tmp.name)
        store.DB = store.BASE / "map.sqlite3"
        store.init()
        self.store = store
        from rsm_core import devices
        from rsm_core import incidents
        self.devices = devices
        self.incidents = incidents

    def tearDown(self):
        self.tmp.cleanup()

    def test_usb_suspend_io_error_and_reused_sdb_name(self):
        boot_old = "boot-old-1111"
        boot_cur = self.devices.get_current_boot_id() or "boot-cur-2222"
        with self.store.connect() as c:
            # Simular eventos reales del día 19: conexión USB DISK 3.2 (62.9 GB), sdb1/sdb2, suspensión, reanudación y desconexión
            evs = self.devices.parse_kernel_context_events([
                {"_BOOT_ID": boot_old, "occurred_at": "2026-12-19T19:00:50-08:00", "MESSAGE": "usb 1-2: Product: USB DISK 3.2"},
                {"_BOOT_ID": boot_old, "occurred_at": "2026-12-19T19:00:51-08:00", "MESSAGE": "sd 2:0:0:0: [sdb] 122880000 512-byte logical blocks: (62.9 GB/58.6 GiB)"},
                {"_BOOT_ID": boot_old, "occurred_at": "2026-12-19T19:00:51-08:00", "MESSAGE": " sdb: sdb1 sdb2"},
                {"_BOOT_ID": boot_old, "occurred_at": "2026-12-19T20:10:00-08:00", "MESSAGE": "PM: suspend entry (deep)"},
                {"_BOOT_ID": boot_old, "occurred_at": "2026-12-19T21:11:56-08:00", "MESSAGE": "PM: suspend exit"},
                {"_BOOT_ID": boot_old, "occurred_at": "2026-12-19T21:11:57-08:00", "MESSAGE": "usb 1-2: USB disconnect, device number 4"},
            ])
            self.devices._store_device_events(c, evs)

            # Simular que hoy OTRO dispositivo diferente ocupa /dev/sdb en el arranque actual
            c.execute(
                """INSERT INTO device_profiles(device_id, commercial_name, model, capacity_human, bus_type, dev_node, is_removable, is_os_disk, connection_state, updated_at)
                   VALUES('serial:OTHER_DISK_999','Otro Disco Nuevo','Otro Disco','128.0 GB','usb','sdb',1,0,'Conectado',?)""",
                (self.store.now(),),
            )

            # Registrar el incidente histórico del día 19 en sdb1
            res = self.incidents._record_incident(c, {
                "occurred_at": "2026-12-19T21:11:57-08:00",
                "boot_id": boot_old,
                "source_name": "kernel_dmesg",
                "title": "Buffer I/O error on dev sdb1, logical block 0, lost sync page write",
                "evidence": "Buffer I/O error on dev sdb1, logical block 0, lost sync page write",
            })
            self.assertEqual(res, "new")

            rows = self.incidents.list_incidents(c, {"device": "USB DISK 3.2"})
            self.assertEqual(len(rows), 1)
            inc = self.incidents.incident_detail(c, rows[0]["id"])
            self.assertEqual(inc["device_name"], "USB DISK 3.2")
            self.assertNotEqual(inc["device_id"], "serial:OTHER_DISK_999")
            self.assertEqual(inc["partition_name"], "/dev/sdb1")
            self.assertEqual(inc["lifecycle_state"], "Dispositivo desconectado")
            self.assertEqual(inc["error_type"], "Error de escritura en memoria USB")
            self.assertIn("suspensión", inc["diagnosis"]["why_it_happened"].lower())
            self.assertIn("no identificable", inc["diagnosis"]["responsible_process"].lower())
            self.assertGreaterEqual(len(inc["timeline"]), 4)

    def test_deduplication_across_sources_and_real_recurrence(self):
        cur_boot = self.devices.get_current_boot_id() or "boot-cur"
        now_iso = self.store.now()
        with self.store.connect() as c:
            r1 = self.incidents._record_incident(c, {
                "occurred_at": now_iso,
                "boot_id": cur_boot,
                "source_name": "kernel_dmesg",
                "title": "KHO: Failed to reserve lowmem scratch buffer",
                "evidence": "KHO: Failed to reserve lowmem scratch buffer",
            })
            # Mismo evento reportado por journalctl_system en el mismo minuto y arranque -> duplicado
            r2 = self.incidents._record_incident(c, {
                "occurred_at": now_iso,
                "boot_id": cur_boot,
                "source_name": "journalctl_system",
                "title": "KHO: Failed to reserve lowmem scratch buffer",
                "evidence": "KHO: Failed to reserve lowmem scratch buffer",
            })
            self.assertEqual(r1, "new")
            self.assertEqual(r2, "duplicate")

            # Recurrencia real en otro arranque / hora
            r3 = self.incidents._record_incident(c, {
                "occurred_at": "2026-12-20T10:00:00-08:00",
                "boot_id": "other-boot",
                "source_name": "kernel_dmesg",
                "title": "KHO: Failed to reserve lowmem scratch buffer",
                "evidence": "KHO: Failed to reserve lowmem scratch buffer",
            })
            self.assertEqual(r3, "updated")
            rows = self.incidents.list_incidents(c, {"q": "KHO"})
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["occurrences_count"], 2)

    def test_active_vs_historical_and_filters(self):
        cur_boot = self.devices.get_current_boot_id() or "boot-cur"
        now_iso = self.store.now()
        with self.store.connect() as c:
            self.incidents._record_incident(c, {
                "occurred_at": now_iso,
                "boot_id": cur_boot,
                "source_name": "journalctl_user",
                "title": "Error activo reciente en servicio local",
                "evidence": "timeout connecting",
            })
            self.incidents._record_incident(c, {
                "occurred_at": "2026-12-18T08:00:00-08:00",
                "boot_id": "old-boot-xyz",
                "source_name": "journalctl_system",
                "title": "Error antiguo de arranque previo",
                "evidence": "old warning",
            })
            active = self.incidents.list_incidents(c, {"lifecycle": "Activo"})
            hist = self.incidents.list_incidents(c, {"lifecycle": "Histórico"})
            self.assertEqual(len(active), 1)
            self.assertEqual(len(hist), 1)

            # Verificar reverificación y marcado como revisado
            det = self.incidents.mark_reviewed(c, active[0]["id"])
            self.assertIsNotNone(det["reviewed_at"])

            # Integridad SQLite y claves foráneas
            self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_internal_disk_identification_from_lsblk(self):
        fake_lsblk = json.dumps({
            "blockdevices": [{
                "name": "nvme0n1", "path": "/dev/nvme0n1", "type": "disk", "size": 500107862016,
                "model": "WD Blue SN580", "vendor": None, "serial": "NVME123", "uuid": None,
                "partuuid": None, "fstype": None, "mountpoint": None, "tran": "nvme", "rm": False, "hotplug": False,
                "children": [
                    {"name": "nvme0n1p2", "path": "/dev/nvme0n1p2", "size": 499000000000, "fstype": "ext4", "uuid": "UUID-ROOT", "mountpoint": "/"}
                ],
            }]
        })
        def fake_runner(cmd, **kwargs):
            if cmd[0] == "lsblk":
                return SimpleNamespace(returncode=0, stdout=fake_lsblk, stderr="")
            return SimpleNamespace(returncode=1, stdout="", stderr="")
        with self.store.connect() as c:
            devs = self.devices.scan_live_devices(c, runner=fake_runner)
            self.assertEqual(len(devs), 1)
            self.assertTrue(devs[0]["is_os_disk"])
            self.assertFalse(devs[0]["is_removable"])


if __name__ == "__main__":
    unittest.main()
