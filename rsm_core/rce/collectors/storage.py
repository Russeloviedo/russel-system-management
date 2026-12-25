"""Recolector especializado de Almacenamiento (HDD, SSD, NVMe, USB, particiones, errores I/O)."""

from __future__ import annotations

from typing import Any

from rsm_core.rce.evidence_validator import make_evidence


def collect_storage(c, n: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    ev: list[dict[str, Any]] = []
    devs = [dict(r) for r in c.execute("SELECT * FROM device_profiles ORDER BY connection_state='Conectado' DESC LIMIT 12")]
    for d in devs:
        ev.append(
            make_evidence(
                f"dev_{d['device_id']}",
                f"Unidad {d.get('commercial_name') or d.get('dev_node')}",
                f"{d.get('capacity_human') or '?'} · Bus: {d.get('bus_type') or 'n/d'} · FS: {d.get('fs_type') or 'n/d'} · Montaje: {d.get('mountpoint') or 'Sin montar'} · Estado: {d.get('connection_state')}",
                "device_profiles / lsblk",
                fecha_observacion=d.get("updated_at") or "",
            )
        )
    if not devs:
        ev.append(make_evidence("storage_none", "Unidades registradas", None, "device_profiles"))
    return ev
