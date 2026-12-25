"""Identificación inteligente de dispositivos de almacenamiento y correlación de eventos (V3)."""

from __future__ import annotations

import datetime
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from rsm_core.store import dump, now, uid

_DEV_RE = re.compile(r"\b(nvme\d+n\d+(?:p\d+)?|sd[a-z]+\d*|sr\d+|mmcblk\d+(?:p\d+)?|usb\s*\d+-\d+(?:\.\d+)?)\b", re.I)


def get_current_boot_id() -> str:
    p = Path("/proc/sys/kernel/random/boot_id")
    try:
        if p.exists():
            return p.read_text(encoding="utf-8").strip()
    except OSError:
        pass
    return ""


def _human_size(size_bytes: int | float | None) -> str:
    if not size_bytes or size_bytes <= 0:
        return "Desconocida"
    val = float(size_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if val < 1000.0 or unit == "TB":
            return f"{val:.1f} {unit}" if unit != "B" else f"{int(val)} B"
        val /= 1000.0
    return f"{size_bytes} B"


def _base_dev(name: str) -> str:
    n = (name or "").lower().removeprefix("/dev/")
    m = re.match(r"^(nvme\d+n\d+|mmcblk\d+)", n)
    if m:
        return m.group(1)
    m2 = re.match(r"^(sd[a-z]+|sr\d+)", n)
    return m2.group(1) if m2 else n


def _udev_props(dev_path: str, runner=subprocess.run) -> dict[str, str]:
    props: dict[str, str] = {}
    if not dev_path or not Path(dev_path).exists():
        return props
    try:
        res = runner(["udevadm", "info", "--query=property", f"--name={dev_path}"], capture_output=True, text=True, timeout=2)
        if res.returncode == 0:
            for ln in res.stdout.splitlines():
                if "=" in ln:
                    k, v = ln.split("=", 1)
                    props[k.strip()] = v.strip()
    except Exception:
        pass
    return props


def scan_live_devices(c, runner=subprocess.run) -> list[dict[str, Any]]:
    """Inspecciona dispositivos conectados en solo lectura mediante lsblk + udevadm + findmnt."""
    ts = now()
    live_ids: set[str] = set()
    devices: list[dict[str, Any]] = []
    try:
        res = runner(
            ["lsblk", "--json", "-b", "-o", "NAME,KNAME,PATH,TYPE,SIZE,MODEL,VENDOR,SERIAL,UUID,PARTUUID,FSTYPE,MOUNTPOINT,TRAN,RM,HOTPLUG"],
            capture_output=True, text=True, timeout=3,
        )
        if res.returncode != 0 or not res.stdout.strip():
            return []
        data = json.loads(res.stdout)
    except Exception:
        return []

    for blk in data.get("blockdevices", []):
        name = str(blk.get("name") or "")
        if not name or name.startswith("loop"):
            continue
        path = str(blk.get("path") or f"/dev/{name}")
        props = _udev_props(path, runner=runner)
        children = blk.get("children") or []
        mounts = [blk.get("mountpoint")] + [ch.get("mountpoint") for ch in children]
        mounts_clean = [m for m in mounts if m]
        is_os = any(m in ("/", "/boot", "/boot/efi") for m in mounts_clean)
        serial = str(blk.get("serial") or props.get("ID_SERIAL_SHORT") or props.get("ID_SERIAL") or "").strip()
        uuid = str(blk.get("uuid") or props.get("ID_FS_UUID") or "").strip()
        partuuid = str(blk.get("partuuid") or props.get("ID_PART_ENTRY_UUID") or "").strip()
        id_path = props.get("ID_PATH", "")
        dev_id = (
            f"serial:{serial}" if serial
            else f"uuid:{uuid}" if uuid
            else f"partuuid:{partuuid}" if partuuid
            else f"path:{id_path}" if id_path
            else f"dev:{name}"
        )
        vendor = str(blk.get("vendor") or props.get("ID_VENDOR") or "").strip()
        model = str(blk.get("model") or props.get("ID_MODEL") or name).strip()
        comm_name = " ".join(x for x in (vendor, model) if x and x.lower() not in model.lower()) or model or name
        size_b = int(blk.get("size") or 0)
        bus = str(blk.get("tran") or props.get("ID_BUS") or "").strip().lower()
        removable = bool(blk.get("rm") or blk.get("hotplug") or bus == "usb")
        fs_types = sorted({str(x) for x in [blk.get("fstype")] + [ch.get("fstype") for ch in children] if x})
        parts = [
            {
                "name": ch.get("name"),
                "path": ch.get("path"),
                "size_human": _human_size(ch.get("size")),
                "fstype": ch.get("fstype"),
                "uuid": ch.get("uuid"),
                "mountpoint": ch.get("mountpoint"),
            }
            for ch in children
        ]
        live_ids.add(dev_id)
        existing = c.execute("SELECT first_seen, last_connected, last_disconnected FROM device_profiles WHERE device_id=?", (dev_id,)).fetchone()
        first_seen = existing["first_seen"] if existing and existing["first_seen"] else ts
        last_conn = ts
        last_disc = existing["last_disconnected"] if existing else None
        c.execute(
            """INSERT OR REPLACE INTO device_profiles(
                device_id, commercial_name, vendor, model, serial, uuid, capacity_bytes, capacity_human,
                bus_type, fs_type, dev_node, partitions_json, mountpoint, is_removable, is_os_disk,
                connection_state, first_seen, last_connected, last_disconnected, updated_at, details_json
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                dev_id, comm_name, vendor, model, serial, uuid, size_b, _human_size(size_b),
                bus, ", ".join(fs_types), name, dump(parts), ", ".join(mounts_clean),
                1 if removable else 0, 1 if is_os else 0, "Conectado",
                first_seen, last_conn, last_disc, ts,
                dump({"path": path, "id_path": id_path}),
            ),
        )
        devices.append({
            "device_id": dev_id,
            "commercial_name": comm_name,
            "capacity_human": _human_size(size_b),
            "bus_type": bus,
            "dev_node": name,
            "mountpoint": ", ".join(mounts_clean),
            "connection_state": "Conectado",
            "is_removable": removable,
            "is_os_disk": is_os,
        })

    # Marcar como desconectados los que ya no aparecen en lsblk
    for r in c.execute("SELECT device_id, connection_state, last_disconnected FROM device_profiles").fetchall():
        if r["device_id"] not in live_ids and r["connection_state"] == "Conectado":
            c.execute(
                "UPDATE device_profiles SET connection_state='Desconectado', last_disconnected=?, updated_at=? WHERE device_id=?",
                (r["last_disconnected"] or ts, ts, r["device_id"]),
            )
    return devices


def parse_kernel_context_events(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Extrae eventos de USB, particiones, suspensión, reanudación y montaje desde entradas journalctl."""
    events: list[dict[str, Any]] = []
    for obj in entries:
        msg = str(obj.get("MESSAGE") or "").strip()
        if not msg:
            continue
        low = msg.lower()
        boot_id = str(obj.get("_BOOT_ID") or "")
        usec = obj.get("__REALTIME_TIMESTAMP")
        ev_time = (
            datetime.datetime.fromtimestamp(int(usec) / 1e6).astimezone().isoformat(timespec="seconds")
            if usec else str(obj.get("occurred_at") or now())
        )
        ev_type = None
        dev_node = ""
        m_dev = _DEV_RE.search(msg)
        if m_dev:
            dev_node = m_dev.group(1).lower().replace(" ", "")

        if "new high-speed usb" in low or "new superspeed usb" in low or "usb-storage" in low or ("product:" in low and "usb" in low):
            ev_type = "usb_connect"
        elif "usb disconnect" in low:
            ev_type = "usb_disconnect"
        elif "attached scsi" in low or "logical blocks:" in low or re.search(r"\b(sd[a-z]+):\s+sd[a-z]+\d+", low):
            ev_type = "disk_attach"
        elif "suspend entry" in low or "entering sleep" in low:
            ev_type = "suspend"
        elif "suspend exit" in low or "waking up from system sleep" in low or "pm: resume" in low:
            ev_type = "resume"
        elif "buffer i/o error" in low or "lost sync page write" in low or "i/o error" in low:
            ev_type = "io_error"
        elif "exfat-fs" in low or "fat-fs" in low or "was not properly unmounted" in low or "volume was not properly unmounted" in low:
            ev_type = "unmount_warning"
        elif "reboot" in low or "shutting down" in low:
            ev_type = "shutdown"

        if ev_type:
            events.append({
                "event_type": ev_type,
                "event_time": ev_time,
                "boot_id": boot_id,
                "dev_node": _base_dev(dev_node) if dev_node else "",
                "raw_node": dev_node,
                "summary": msg[:240],
                "details": {"message": msg[:500]},
            })
    return events


def collect_kernel_events(c, since_days: int = 7, runner=subprocess.run) -> list[dict[str, Any]]:
    """Consulta eventos de contexto del kernel en journalctl (solo lectura, con límite)."""
    since = (datetime.datetime.now().astimezone() - datetime.timedelta(days=since_days)).strftime("%Y-%m-%d %H:%M:%S")
    try:
        proc = runner(
            ["journalctl", "-k", "--since", since, "-n", "250", "-o", "json", "--no-pager"],
            capture_output=True, text=True, timeout=5,
        )
        if proc.returncode != 0:
            return []
        objs = []
        for ln in proc.stdout.splitlines():
            if ln.strip():
                try:
                    objs.append(json.loads(ln))
                except json.JSONDecodeError:
                    pass
    except Exception:
        return []

    events = parse_kernel_context_events(objs)
    _store_device_events(c, events)
    return events


def _store_device_events(c, events: list[dict[str, Any]]) -> None:
    """Persiste eventos relevantes de dispositivos sin duplicarlos y actualiza perfiles históricos."""
    cur_model: dict[str, dict[str, Any]] = {}
    for ev in events:
        msg = ev["summary"]
        # Detectar modelo/capacidad en mensajes del kernel (ej. "Product: USB DISK 3.2" o "[sdb] 122880000 512-byte logical blocks: (62.9 GB/58.6 GiB)")
        m_prod = re.search(r"Product:\s*(.+)$", msg, re.I)
        if m_prod:
            cur_model["last"] = {"name": m_prod.group(1).strip(), "time": ev["event_time"], "boot_id": ev["boot_id"]}
        m_cap = re.search(r"\[(\w+)\].*?\(([0-9.]+\s*[GMK]B)", msg, re.I)
        dev_id = None
        if ev["dev_node"]:
            # Buscar perfil conectado o histórico por boot_id + dev_node
            last_p = cur_model.get("last")
            if m_cap and last_p and last_p["boot_id"] == ev["boot_id"]:
                cap_str = m_cap.group(2)
                dev_id = f"hist:{last_p['name']}:{cap_str}"
                existing = c.execute("SELECT * FROM device_profiles WHERE device_id=?", (dev_id,)).fetchone()
                if not existing:
                    c.execute(
                        """INSERT INTO device_profiles(
                            device_id, commercial_name, model, capacity_human, bus_type, dev_node,
                            is_removable, is_os_disk, connection_state, first_seen, last_connected, updated_at, details_json
                        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (
                            dev_id, last_p["name"], last_p["name"], cap_str, "usb", ev["dev_node"],
                            1, 0, "Desconectado", last_p["time"], last_p["time"], now(),
                            dump({"inferred_from_kernel": True, "boot_id": ev["boot_id"]}),
                        ),
                    )
            if ev["event_type"] == "usb_disconnect":
                c.execute(
                    "UPDATE device_profiles SET connection_state='Desconectado', last_disconnected=? WHERE dev_node=? AND is_removable=1",
                    (ev["event_time"], ev["dev_node"]),
                )

        ev_id = f"ev:{ev['event_time']}:{ev['event_type']}:{ev['dev_node']}:{hash(msg) & 0xfffffff}"
        c.execute(
            "INSERT OR IGNORE INTO device_events(id, device_id, dev_node, boot_id, event_type, event_time, summary, details_json) VALUES(?,?,?,?,?,?,?,?)",
            (ev_id, dev_id, ev["dev_node"], ev["boot_id"], ev["event_type"], ev["event_time"], msg, dump(ev["details"])),
        )


def _parse_iso(ts: str | None) -> datetime.datetime | None:
    if not ts:
        return None
    try:
        return datetime.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None


def correlate_incident_device_and_timeline(
    c,
    title: str,
    evidence: str,
    occurred_at: str,
    boot_id: str | None = None,
    runner=subprocess.run,
) -> dict[str, Any]:
    """Correlaciona dispositivo real (por boot_id + tiempo + eventos, sin confundir sdb reciclado) y arma línea de tiempo."""
    text = f"{title}\n{evidence}"
    m_dev = _DEV_RE.search(text)
    raw_part = m_dev.group(1).lower().replace(" ", "") if m_dev else ""
    base_dev = _base_dev(raw_part) if raw_part else ""

    occ_dt = _parse_iso(occurred_at)
    all_events = [dict(r) for r in c.execute("SELECT * FROM device_events ORDER BY event_time ASC LIMIT 500").fetchall()]
    nearby: list[dict[str, Any]] = []
    for ev in all_events:
        ev_dt = _parse_iso(ev["event_time"])
        if occ_dt and ev_dt:
            diff_s = (occ_dt - ev_dt).total_seconds()
            same_boot = bool(boot_id and ev.get("boot_id") and boot_id == ev["boot_id"])
            # Ventana de correlación: 6h antes hasta 20min después del incidente
            if (-1200 <= diff_s <= 21600) and (same_boot or abs(diff_s) <= 10800):
                if not base_dev or ev.get("dev_node") in ("", base_dev) or ev["event_type"] in ("suspend", "resume", "usb_connect", "usb_disconnect"):
                    nearby.append(ev)

    # Identificar el dispositivo histórico exacto
    matched_profile = None
    confidence = "Bajo"
    if base_dev:
        # 1. Buscar perfil cuyo device_id apareció en eventos cercanos
        for ev in reversed(nearby):
            if ev.get("device_id"):
                matched_profile = c.execute("SELECT * FROM device_profiles WHERE device_id=?", (ev["device_id"],)).fetchone()
                if matched_profile:
                    confidence = "Alto"
                    break
        # 2. Si el incidente es del arranque actual y un dispositivo vivo coincide con base_dev
        cur_boot = get_current_boot_id()
        if not matched_profile and boot_id and cur_boot and boot_id == cur_boot:
            matched_profile = c.execute(
                "SELECT * FROM device_profiles WHERE dev_node=? AND connection_state='Conectado' ORDER BY updated_at DESC LIMIT 1",
                (base_dev,),
            ).fetchone()
            if matched_profile:
                confidence = "Alto"
        # 3. Buscar perfil histórico por nombre de nodo en ventana temporal cercana (sin asumir que el actual sea el mismo)
        if not matched_profile:
            cand = c.execute(
                "SELECT * FROM device_profiles WHERE dev_node=? ORDER BY updated_at DESC LIMIT 1",
                (base_dev,),
            ).fetchone()
            if cand and cand["last_connected"] and occ_dt:
                lc_dt = _parse_iso(cand["last_connected"])
                if lc_dt and abs((occ_dt - lc_dt).total_seconds()) <= 21600:
                    matched_profile = cand
                    confidence = "Medio"

    # Verificar si hubo desconexión / suspensión en la ventana cercana
    had_usb_connect = any(e["event_type"] in ("usb_connect", "disk_attach") for e in nearby)
    had_suspend_resume = any(e["event_type"] in ("suspend", "resume") for e in nearby)
    had_disconnect = any(e["event_type"] == "usb_disconnect" for e in nearby)
    had_unmount_warn = any(e["event_type"] == "unmount_warning" for e in nearby)
    is_io_error = any(k in text.lower() for k in ("buffer i/o error", "lost sync page write", "i/o error", "read-only file system"))

    prof = dict(matched_profile) if matched_profile else None
    conn_state = prof["connection_state"] if prof else ("Desconectado" if (had_disconnect or (base_dev and boot_id != get_current_boot_id())) else "No verificado")
    if base_dev and not prof:
        # Comprobar si actualmente existe otro dispositivo usando ese nombre para advertirlo
        cur_holder = c.execute("SELECT commercial_name FROM device_profiles WHERE dev_node=? AND connection_state='Conectado'", (base_dev,)).fetchone()
        if cur_holder and boot_id and boot_id != get_current_boot_id():
            conn_state = f"Desconectado (nota: otro dispositivo usa ahora /dev/{base_dev})"

    timeline = [
        {
            "time": e["event_time"],
            "type": e["event_type"],
            "summary": e["summary"],
            "boot_id": e.get("boot_id") or "",
            "fact_kind": "Hecho comprobado",
        }
        for e in nearby[-10:]
    ]
    timeline.append({
        "time": occurred_at,
        "type": "incident",
        "summary": title,
        "boot_id": boot_id or "",
        "fact_kind": "Hecho comprobado",
    })
    timeline.sort(key=lambda x: x["time"])

    # Procesos con archivos abiertos solo si está conectado y montado actualmente (solo lectura)
    open_procs: list[str] = []
    if prof and prof["connection_state"] == "Conectado" and prof.get("mountpoint"):
        mp = prof["mountpoint"].split(",")[0].strip()
        if mp and Path(mp).exists() and shutil.which("lsof"):
            try:
                lp = runner(["lsof", "-n", "-P", "+f", "--", mp], capture_output=True, text=True, timeout=2)
                if lp.returncode == 0:
                    for ln in lp.stdout.splitlines()[1:6]:
                        parts = ln.split()
                        if parts:
                            open_procs.append(f"{parts[0]} (PID {parts[1]})")
            except Exception:
                pass

    return {
        "device_id": prof["device_id"] if prof else None,
        "device_name": prof["commercial_name"] if prof else ("Dispositivo no identificado" if base_dev else None),
        "capacity_human": prof["capacity_human"] if prof else None,
        "bus_type": prof["bus_type"] if prof else ("usb" if (had_usb_connect or had_disconnect) else None),
        "is_removable": bool(prof["is_removable"]) if prof else (had_usb_connect or had_disconnect),
        "is_os_disk": bool(prof["is_os_disk"]) if prof else False,
        "partition_name": f"/dev/{raw_part}" if raw_part else None,
        "mountpoint": prof.get("mountpoint") if prof else None,
        "connection_state": conn_state,
        "confidence": confidence if base_dev else "Medio",
        "had_usb_connect": had_usb_connect,
        "had_suspend_resume": had_suspend_resume,
        "had_disconnect": had_disconnect,
        "had_unmount_warn": had_unmount_warn,
        "is_io_error": is_io_error,
        "open_processes": open_procs,
        "timeline": timeline,
    }


def list_devices(c) -> list[dict[str, Any]]:
    rows = [dict(r) for r in c.execute("SELECT * FROM device_profiles ORDER BY connection_state='Conectado' DESC, updated_at DESC").fetchall()]
    for d in rows:
        d["partitions"] = json.loads(d.get("partitions_json") or "[]")
        d["incidents_count"] = c.execute("SELECT COUNT(*) FROM incidents WHERE device_id=?", (d["device_id"],)).fetchone()[0]
    return rows


def device_detail(c, device_id: str) -> dict[str, Any]:
    r = c.execute("SELECT * FROM device_profiles WHERE device_id=?", (device_id,)).fetchone()
    if not r:
        raise ValueError("Dispositivo no encontrado")
    d = dict(r)
    d["partitions"] = json.loads(d.get("partitions_json") or "[]")
    d["events"] = [dict(e) for e in c.execute("SELECT * FROM device_events WHERE device_id=? OR (dev_node=? AND dev_node!='') ORDER BY event_time DESC LIMIT 30", (device_id, d.get("dev_node") or ""))]
    d["incidents"] = [dict(i) for i in c.execute("SELECT id, title, severity, lifecycle_state, state, last_seen, occurrences_count FROM incidents WHERE device_id=? ORDER BY last_seen DESC LIMIT 20", (device_id,))]
    return d
