"""Recolectores especializados de Hardware y Rendimiento (CPU, multi-GPU, RAM, Placa madre, sensores)."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from rsm_core.rce.evidence_validator import make_evidence
from rsm_core.store import node, row


def _read_sysfs_gpus() -> list[dict[str, Any]]:
    gpus: list[dict[str, Any]] = []
    drm = Path("/sys/class/drm")
    if not drm.exists():
        return gpus
    for card in sorted(drm.glob("card[0-9]*")):
        if "-" in card.name:
            continue
        dev = card / "device"
        if not dev.exists():
            continue
        info: dict[str, Any] = {"card": card.name}
        for fname, key in (
            ("mem_info_vram_total", "vram_total"),
            ("mem_info_vram_used", "vram_used"),
            ("gpu_busy_percent", "gpu_busy"),
        ):
            fp = dev / fname
            if fp.is_file():
                try:
                    info[key] = int(fp.read_text().strip())
                except Exception:
                    pass
        uevent = dev / "uevent"
        if uevent.is_file():
            try:
                for ln in uevent.read_text().splitlines():
                    if ln.startswith("DRIVER="):
                        info["driver"] = ln.split("=", 1)[1].strip()
                    elif ln.startswith("PCI_SLOT_NAME="):
                        info["pci"] = ln.split("=", 1)[1].strip()
            except Exception:
                pass
        gpus.append(info)
    return gpus


def collect_hardware(c, n: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    ev: list[dict[str, Any]] = []
    # CPU desde inventario + psutil
    cpu_r = row(c, "cpu")
    if cpu_r:
        cn = node(cpu_r)
        cpu_val = f"{cn.get('name')} ({cn['model']})" if cn.get("model") and cn["model"] not in str(cn.get("name", "")) else (cn.get("name") or cn.get("model"))
        ev.append(make_evidence("hw_cpu_model", "Procesador", cpu_val, "Inventario Hardware", fecha_observacion=cn.get("seen") or ""))
    try:
        import psutil
        ev.append(make_evidence("cpu_arch", "Arquitectura", os.uname().machine, "os.uname"))
        ev.append(make_evidence("cpu_cores_phys", "Núcleos físicos", psutil.cpu_count(logical=False), "psutil"))
        ev.append(make_evidence("cpu_cores_log", "Hilos lógicos", psutil.cpu_count(logical=True), "psutil"))
        cf = psutil.cpu_freq()
        if cf:
            ev.append(make_evidence("cpu_freq_cur", "Frecuencia CPU actual", round(cf.current), "psutil.cpu_freq", unidad="MHz"))
            if cf.max:
                ev.append(make_evidence("cpu_freq_max", "Frecuencia CPU máxima", round(cf.max), "psutil.cpu_freq", unidad="MHz"))
        vm = psutil.virtual_memory()
        ev.append(make_evidence("ram_total", "RAM total", round(vm.total / (1024**3), 2), "psutil.virtual_memory", unidad="GiB"))
        ev.append(make_evidence("ram_avail", "RAM disponible", round(vm.available / (1024**3), 2), "psutil.virtual_memory", unidad="GiB"))
        ev.append(make_evidence("ram_used_pct", "Uso RAM", round(vm.percent, 1), "psutil.virtual_memory", unidad="%"))
        if hasattr(vm, "cached"):
            ev.append(make_evidence("ram_cached", "RAM caché", round(vm.cached / (1024**3), 2), "psutil.virtual_memory", unidad="GiB"))
        sw = psutil.swap_memory()
        ev.append(make_evidence("swap_total", "Swap total", round(sw.total / (1024**3), 2), "psutil.swap_memory", unidad="GiB"))
        ev.append(make_evidence("swap_used", "Swap utilizado", round(sw.used / (1024**3), 2), "psutil.swap_memory", unidad="GiB"))
    except Exception:
        pass

    # Multi-GPU sin mezclar métricas de tarjetas distintas
    gpu_r = row(c, "gpu")
    inv_vram_total = None
    inv_gpu_seen = ""
    if gpu_r:
        gn = node(gpu_r)
        inv_gpu_seen = gn.get("seen") or ""
        ev.append(make_evidence("hw_gpu_model", "GPU principal (inventario)", gn.get("model") or gn.get("name"), "Inventario Hardware", fecha_observacion=inv_gpu_seen))
        if gn.get("driver"):
            ev.append(make_evidence("hw_gpu_driver", "Controlador GPU", gn.get("driver"), "Inventario Hardware", fecha_observacion=inv_gpu_seen))
        inv_vram_total = gn.get("vram") or gn.get("vram_total")
    sys_gpus = _read_sysfs_gpus()
    for g in sys_gpus:
        prefix = f"gpu_{g['card']}"
        if g.get("driver"):
            ev.append(make_evidence(f"{prefix}_driver", f"Controlador {g['card']}", g["driver"], f"sysfs ({g['card']})"))
        if "vram_total" in g:
            tot_gib = round(g["vram_total"] / (1024**3), 2)
            ev.append(make_evidence(f"{prefix}_vram_total", f"VRAM total ({g['card']})", tot_gib, f"sysfs ({g['card']})", unidad="GiB"))
            if "vram_used" in g:
                used_gib = round(g["vram_used"] / (1024**3), 2)
                free_gib = round(max(0.0, tot_gib - used_gib), 2)
                ev.append(make_evidence(f"{prefix}_vram_used", f"VRAM utilizada ({g['card']})", used_gib, f"sysfs ({g['card']})", unidad="GiB"))
                ev.append(make_evidence(f"{prefix}_vram_free", f"VRAM disponible ({g['card']})", free_gib, f"sysfs ({g['card']})", unidad="GiB"))
            else:
                ev.append(make_evidence(f"{prefix}_vram_free", f"VRAM disponible ({g['card']})", None, f"sysfs ({g['card']})", limitaciones=["No se conoce VRAM utilizada; no se infiere disponibilidad."]))
        if "gpu_busy" in g:
            ev.append(make_evidence(f"{prefix}_busy", f"Uso gráfico ({g['card']})", g["gpu_busy"], f"sysfs ({g['card']})", unidad="%"))
    if not any("vram_total" in g for g in sys_gpus) and inv_vram_total is not None:
        ev.append(make_evidence("inv_vram_total", "VRAM total (inventario)", inv_vram_total, "Inventario GPU", unidad="GiB" if isinstance(inv_vram_total, (int, float)) else "", fecha_observacion=inv_gpu_seen, limitaciones=["VRAM utilizada en vivo no disponible; no se calcula VRAM libre."]))

    # Placa madre
    board_r = row(c, "board")
    if board_r:
        bn = node(board_r)
        ev.append(make_evidence("hw_board", "Placa madre", bn.get("model") or bn.get("name"), "DMI / Inventario", fecha_observacion=bn.get("seen") or ""))
    return ev


def collect_performance(c, n: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    ev: list[dict[str, Any]] = []
    try:
        from rsm_core.inventory import metrics
        m = metrics()
        for k, u in (("CPU", "%"), ("MHz", "MHz"), ("RAM", "%"), ("RAM GiB", "GiB"), ("Swap", "%"), ("GPU", "%"), ("VRAM", "%"), ("VRAM GiB", "GiB"), ("Disco", "%"), ("Libre GiB", "GiB"), ("Horas", "h")):
            if k in m and m[k] is not None:
                ev.append(make_evidence(f"perf_{k}", k, m[k], "Métricas en vivo (psutil/sysfs)", unidad=u))
        for s_name, vals in (m.get("Temperaturas") or {}).items():
            if isinstance(vals, list) and vals:
                ev.append(make_evidence(f"temp_{s_name}", f"Temperatura ({s_name})", round(max(float(x) for x in vals), 1), "Sensores hwmon", unidad="°C"))
    except Exception:
        pass
    # Top procesos por RAM/CPU (solo nombres, sin argumentos ni secretos)
    try:
        import psutil
        procs = []
        for p in psutil.process_iter(["name", "memory_percent"]):
            try:
                mp = float(p.info.get("memory_percent") or 0)
                if mp >= 1.0:
                    procs.append((mp, p.info.get("name") or "?"))
            except Exception:
                pass
        procs.sort(reverse=True)
        if procs:
            ev.append(make_evidence("top_ram_procs", "Procesos con mayor RAM", ", ".join(f"{nm} ({mp:.1f}%)" for mp, nm in procs[:5]), "psutil.process_iter"))
    except Exception:
        pass
    return ev
