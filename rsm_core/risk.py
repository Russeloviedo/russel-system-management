"""Motor conservador de evaluación de riesgo de desinstalación para Russel System Map V3."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from datetime import datetime, timedelta
from typing import Any

from rsm_core.store import dump, node, now, record, row

RULES_VERSION = "1.1.0"
MAX_CACHE_AGE_HOURS = 24

_SAFE_PKG_RE = re.compile(r"^[a-zA-Z0-9.+_-]+$")
_SAFE_UNIT_RE = re.compile(r"^[a-zA-Z0-9@.+_-]+$")

_SYSTEM_CATEGORIES = {
    "Administración",
    "Sistema",
    "Sistema operativo",
    "Seguridad",
    "Redes",
    "Hardware",
}

_PROTECTED_PKG_PATTERNS = (
    r"^linux-",
    r"^grub",
    r"^systemd",
    r"^apt($|-)",
    r"^dpkg($|-)",
    r"^ubuntu-desktop",
    r"^ubuntu-minimal",
    r"^ubuntu-standard",
    r"^ubuntu-release-upgrader",
    r"^update-manager",
    r"^update-notifier",
    r"^gnome-disk-utility$",
    r"^gnome-shell",
    r"^gnome-session",
    r"^gdm3?$",
    r"^network-manager",
    r"^ufw$",
    r"^openssh-",
    r"^python3($|-minimal)",
    r"^sqlite3?$",
    r"^cryptsetup",
    r"^xorg$",
    r"^wayland",
)


def _matches_protected_pkg(pkg: str) -> bool:
    p = (pkg or "").strip().lower()
    if not p:
        return False
    return any(re.search(pat, p) for pat in _PROTECTED_PKG_PATTERNS)


def classify_origin(n: dict[str, Any], pkg_info: dict[str, Any] | None = None, rdeps: list[str] | None = None) -> str:
    """Distingue entre componente propio del sistema ('sistema') o instalado por el usuario ('usuario')."""
    if n.get("user_installed_override") == "usuario":
        return "usuario"
    if n.get("protected"):
        return "sistema"
    if n.get("kind") in ("Hardware", "Sistema operativo", "Servicio", "Red", "Seguridad"):
        return "sistema"
    if (n.get("category") or "") in _SYSTEM_CATEGORIES:
        return "sistema"
    pkg = (pkg_info or {}).get("package") or n.get("package") or ""
    if _matches_protected_pkg(pkg):
        return "sistema"
    prio = ((pkg_info or {}).get("priority") or "").lower()
    ess = ((pkg_info or {}).get("essential") or "").lower()
    if ess == "yes" or prio in ("required", "important"):
        return "sistema"
    if any(_matches_protected_pkg(d) for d in (rdeps or [])):
        return "sistema"
    path = str(n.get("path") or "")
    if path.startswith(("/sbin/", "/usr/sbin/")):
        return "sistema"
    return "usuario"


def resolve_package(n: dict[str, Any], runner=subprocess.run) -> dict[str, Any]:
    """Resuelve el paquete propietario real, versión, arquitectura, prioridad y si es esencial."""
    pkg = str(n.get("package") or (n.get("name") if n.get("source") == "dpkg" else "") or "").strip()
    bin_path = str(n.get("path") or "").split()[0] if n.get("path") else ""
    if not pkg and bin_path.startswith(("/usr/", "/bin/", "/sbin/")):
        try:
            dp = runner(["dpkg", "-S", bin_path], capture_output=True, text=True, timeout=2)
            if dp.returncode == 0 and ":" in dp.stdout:
                pkg = dp.stdout.split(":", 1)[0].strip()
        except Exception:
            pass
    info: dict[str, Any] = {
        "package": pkg,
        "version": str(n.get("version") or ""),
        "architecture": "",
        "priority": "",
        "essential": "",
        "executable": bin_path,
        "identified": False,
    }
    if pkg and _SAFE_PKG_RE.match(pkg):
        try:
            dq = runner(
                ["dpkg-query", "-W", "-f=${Package}\t${Version}\t${Architecture}\t${Priority}\t${Essential}\n", pkg],
                capture_output=True, text=True, timeout=2,
            )
            if dq.returncode == 0 and "\t" in dq.stdout:
                parts = dq.stdout.strip().split("\t")
                info["package"] = parts[0]
                info["version"] = parts[1] if len(parts) > 1 else info["version"]
                info["architecture"] = parts[2] if len(parts) > 2 else ""
                info["priority"] = parts[3] if len(parts) > 3 else ""
                info["essential"] = parts[4] if len(parts) > 4 else ""
                info["identified"] = True
        except Exception:
            pass
    return info


def query_reverse_deps(n: dict[str, Any], pkg: str, runner=subprocess.run) -> dict[str, Any]:
    """Consulta dependientes directos, inversos y transitivos reales en APT o systemd (solo lectura)."""
    rdeps: list[str] = []
    direct_deps: list[str] = []
    transitive_rdeps: list[str] = []
    verify_cmd = ""
    limitations: list[str] = []
    ok = False
    direct_ok = True
    error = ""
    source = "none"

    if pkg and _SAFE_PKG_RE.match(pkg):
        source = "apt"
        verify_cmd = f"apt-cache rdepends --installed {pkg}"
        try:
            out = runner(["apt-cache", "rdepends", "--installed", pkg], capture_output=True, text=True, timeout=3)
            if out.returncode == 0:
                ok = True
                for ln in out.stdout.splitlines()[2:]:
                    dep = ln.strip().lstrip("|").strip()
                    if dep and dep != pkg and not dep.startswith("Reverse Depends") and dep not in rdeps:
                        rdeps.append(dep)
            else:
                error = (out.stderr or out.stdout or f"apt-cache rdepends devolvió código {out.returncode}").strip()[:200]
                limitations.append(f"Fallo al consultar dependientes inversos APT: {error}")
        except Exception as exc:
            error = str(exc)[:180]
            limitations.append(f"No se pudo ejecutar apt-cache rdepends: {error}")

        # Dependencias directas del paquete
        try:
            dout = runner(["apt-cache", "depends", pkg], capture_output=True, text=True, timeout=3)
            if dout.returncode == 0:
                for ln in dout.stdout.splitlines():
                    m = re.match(r"^\s*(?:Depende|Depends|PreDepende|PreDepends):\s*(\S+)", ln)
                    if m:
                        dname = m.group(1).strip("<>")
                        if dname and dname not in direct_deps:
                            direct_deps.append(dname)
            else:
                direct_ok = False
                limitations.append("Consulta de dependencias directas APT fallida.")
        except Exception:
            direct_ok = False
            limitations.append("No se pudieron consultar las dependencias directas APT.")

        # Dependencias inversas transitivas (1 salto acotado)
        if ok and rdeps:
            for parent_pkg in rdeps[:8]:
                if not _SAFE_PKG_RE.match(parent_pkg):
                    continue
                try:
                    tout = runner(["apt-cache", "rdepends", "--installed", parent_pkg], capture_output=True, text=True, timeout=2)
                    if tout.returncode == 0:
                        for ln in tout.stdout.splitlines()[2:]:
                            tdep = ln.strip().lstrip("|").strip()
                            if tdep and tdep not in (pkg, parent_pkg) and not tdep.startswith("Reverse Depends") and tdep not in rdeps and tdep not in transitive_rdeps:
                                transitive_rdeps.append(tdep)
                except Exception:
                    pass
    elif n.get("kind") == "Servicio" and _SAFE_UNIT_RE.match(str(n.get("name") or "")):
        source = "systemd"
        uname = str(n["name"])
        verify_cmd = f"systemctl list-dependencies --reverse --plain {uname}"
        try:
            out = runner(
                ["systemctl", "list-dependencies", "--reverse", "--plain", uname],
                capture_output=True, text=True, timeout=3,
            )
            if out.returncode == 0:
                ok = True
                for ln in out.stdout.splitlines()[1:]:
                    dep = ln.strip()
                    if dep and dep != uname and dep not in rdeps:
                        rdeps.append(dep)
            else:
                error = (out.stderr or f"systemctl devolvió código {out.returncode}").strip()[:200]
                limitations.append(f"Fallo al consultar unidades dependientes: {error}")
        except Exception as exc:
            error = str(exc)[:180]
            limitations.append(f"No se pudo ejecutar systemctl: {error}")
    else:
        limitations.append("Sin gestor APT ni unidad systemd identificable para consultar dependientes del sistema.")

    return {
        "ok": ok and direct_ok,
        "rdeps_ok": ok,
        "direct_ok": direct_ok,
        "error": error or ("" if direct_ok else "Falló la consulta de dependencias directas APT."),
        "source": source,
        "rdeps": rdeps,
        "direct_deps": direct_deps,
        "transitive_rdeps": transitive_rdeps,
        "verify_cmd": verify_cmd,
        "limitations": limitations,
    }


def simulate_apt_remove(pkg: str, runner=subprocess.run) -> dict[str, Any]:
    """Ejecuta únicamente `apt-get --simulate remove <pkg>` (solo lectura, sin sudo)."""
    if not pkg or not _SAFE_PKG_RE.match(pkg):
        return {
            "supported": False,
            "ok": False,
            "target_confirmed": False,
            "removed": [],
            "extra_removed": [],
            "essential_warning": False,
            "error": "No hay paquete APT identificable para simular.",
        }
    try:
        res = runner(
            ["apt-get", "--simulate", "remove", pkg],
            capture_output=True, text=True, timeout=5,
        )
        removed: list[str] = []
        for ln in res.stdout.splitlines():
            m = re.match(r"^Remv\s+(\S+)", ln.strip())
            if m:
                removed.append(m.group(1))
        txt = (res.stdout + "\n" + res.stderr).lower()
        ess_warn = "essential" in txt or "esencial" in txt or "yes, do as i say" in txt
        target_confirmed = any(x == pkg or x.split(":", 1)[0] == pkg for x in removed)
        err_msg = res.stderr.strip()[:240] if res.returncode != 0 else ""
        if res.returncode == 0 and not target_confirmed:
            err_msg = f"La simulación APT no confirmó la desinstalación del paquete '{pkg}'."
        return {
            "supported": True,
            "ok": res.returncode == 0 and target_confirmed,
            "target_confirmed": target_confirmed,
            "removed": removed,
            "extra_removed": [p for p in removed if p != pkg and p.split(":", 1)[0] != pkg],
            "essential_warning": ess_warn,
            "error": err_msg,
        }
    except Exception as exc:
        return {
            "supported": False,
            "ok": False,
            "target_confirmed": False,
            "removed": [],
            "extra_removed": [],
            "essential_warning": False,
            "error": str(exc)[:180],
        }


def _dpkg_status_fingerprint() -> str:
    try:
        from pathlib import Path
        st = Path("/var/lib/dpkg/status").stat()
        return f"{st.st_mtime_ns}:{st.st_size}"
    except OSError:
        return "unavailable"


def _compute_context_hash(c, node_id: str, pkg: str, ver: str, n: dict[str, Any]) -> str:
    edges = c.execute(
        "SELECT a, b, kind FROM edges WHERE a=? OR b=? ORDER BY a, b, kind",
        (node_id, node_id),
    ).fetchall()
    payload = {
        "pkg": pkg,
        "ver": ver,
        "protected": bool(n.get("protected")),
        "override": n.get("user_installed_override") or "",
        "kind": n.get("kind") or "",
        "edges": [(e[0], e[1], e[2]) for e in edges],
        "dpkg": _dpkg_status_fingerprint(),
        "rules": RULES_VERSION,
    }
    return hashlib.sha256(dump(payload).encode("utf-8")).hexdigest()[:24]


def evaluate_component(
    c,
    node_id: str,
    run_simulation: bool = False,
    runner=subprocess.run,
) -> dict[str, Any]:
    """Evalúa los 5 indicadores independientes + protección sin modificar el sistema."""
    r = row(c, node_id)
    if not r:
        raise ValueError(f"Componente inexistente: {node_id}")
    n = node(r)
    pkg_info = resolve_package(n, runner=runner)
    pkg = pkg_info["package"]
    ver = pkg_info["version"]
    ctx_hash = _compute_context_hash(c, node_id, pkg, ver, n)

    # Reutilizar caché solo si no se pidió simulación, coincide el contexto y está vigente
    if not run_simulation:
        cached = c.execute("SELECT * FROM risk_assessments WHERE node_id=?", (node_id,)).fetchone()
        if cached and cached["package_version"] == ver and cached["rules_version"] == RULES_VERSION:
            try:
                cached_sim = json.loads(cached["simulation_json"] or "{}")
                ev_dt = datetime.fromisoformat(cached["evaluated_at"])
                fresh = (datetime.now().astimezone() - ev_dt.astimezone()) <= timedelta(hours=MAX_CACHE_AGE_HOURS)
            except Exception:
                cached_sim = {}
                fresh = False
            if fresh and cached_sim.get("context_hash") == ctx_hash:
                return {
                    "node_id": node_id,
                    "package_name": cached["package_name"],
                    "package_version": cached["package_version"],
                    "origin_kind": cached["origin_kind"],
                    "usage_freq": cached["usage_freq"],
                    "functional_importance": cached["functional_importance"],
                    "risk_level": cached["risk_level"],
                    "risk_score": cached["risk_score"] if "risk_score" in cached.keys() else 50,
                    "confidence": cached["confidence"],
                    "verification_status": cached["verification_status"],
                    "protected": bool(cached["protected"]),
                    "simulation": cached_sim,
                    "reverse_deps": json.loads(cached["rdeps_json"] or "[]"),
                    "reasons": json.loads(cached["reasons_json"] or "[]"),
                    "limitations": cached["limitations"] or "",
                    "evaluated_at": cached["evaluated_at"],
                    "rules_version": cached["rules_version"],
                }

    u = c.execute("SELECT last, n, seconds, active FROM usage WHERE node=?", (node_id,)).fetchone()
    last_iso = ""
    if u and u["last"]:
        last_iso = datetime.fromtimestamp(float(u["last"])).astimezone().isoformat(timespec="seconds")
        usage_freq = "Uso reciente" if n.get("recent") == "Uso reciente" else "Uso observado anteriormente"
    else:
        usage_freq = "Sin registro de uso"

    # Dependencias en el grafo de RSM (1 y 2 saltos)
    graph_parents = c.execute(
        "SELECT b.id, b.name, b.kind FROM edges e JOIN nodes b ON b.id=e.a WHERE e.b=?",
        (node_id,),
    ).fetchall()
    graph_children = c.execute(
        "SELECT b.id, b.name, b.kind FROM edges e JOIN nodes b ON b.id=e.b WHERE e.a=?",
        (node_id,),
    ).fetchall()
    related_all = list(graph_parents) + list(graph_children)
    affected_projects = sorted({x["name"] for x in related_all if x["kind"] == "Proyecto"})
    related_services = sorted({x["name"] for x in related_all if x["kind"] == "Servicio"})
    related_components = sorted({x["name"] for x in related_all if x["kind"] not in ("Proyecto", "Servicio")})

    dep_query = query_reverse_deps(n, pkg, runner=runner)
    rdeps = dep_query["rdeps"]
    direct_deps = dep_query["direct_deps"]
    transitive_rdeps = dep_query["transitive_rdeps"]
    verify_cmd = dep_query["verify_cmd"]
    rdeps_ok = dep_query["ok"]

    sim = simulate_apt_remove(pkg, runner=runner) if run_simulation else {
        "supported": bool(pkg),
        "ok": False,
        "target_confirmed": False,
        "pending": True,
        "removed": [],
        "extra_removed": [],
        "essential_warning": False,
        "error": "",
    }
    sim["context_hash"] = ctx_hash

    origin_kind = classify_origin(n, pkg_info=pkg_info, rdeps=rdeps + transitive_rdeps)
    manual_protected = bool(n.get("protected"))
    sys_protected = (
        manual_protected
        or origin_kind == "sistema"
        or pkg_info["essential"].lower() == "yes"
        or pkg_info["priority"].lower() in ("required", "important")
        or _matches_protected_pkg(pkg)
        or any(_matches_protected_pkg(d) for d in rdeps + transitive_rdeps)
    )

    reasons: list[str] = []
    lim_list: list[str] = list(dep_query["limitations"])

    # Importancia funcional
    if pkg_info["essential"].lower() == "yes" or _matches_protected_pkg(pkg):
        functional_importance = "Esencial"
        reasons.append("Componente esencial o metapaquete protegido del sistema.")
    elif origin_kind == "sistema" or related_services:
        functional_importance = "Alta"
        reasons.append("Participa en administración, sistema, servicios o escritorio.")
    elif affected_projects:
        functional_importance = "Alta"
        reasons.append(f"Relacionado con proyectos activos: {', '.join(affected_projects[:3])}.")
    elif pkg_info["identified"]:
        functional_importance = "Media" if (rdeps or transitive_rdeps) else "Baja"
    else:
        functional_importance = "Por determinar"

    # Puntaje numérico de riesgo (0 = mínimo riesgo, 100 = máximo riesgo) y nivel
    extra_removed = sim.get("extra_removed") or []
    prot_rdeps = [d for d in rdeps + transitive_rdeps + extra_removed if _matches_protected_pkg(d)]
    if sim.get("essential_warning") or pkg_info["essential"].lower() == "yes":
        risk_score = 98
        risk_level = "Crítico"
        reasons.append("El simulador o dpkg advierte que involucra paquetes esenciales.")
    elif prot_rdeps or _matches_protected_pkg(pkg):
        risk_score = min(92, 72 + len(prot_rdeps) * 5 + len(affected_projects) * 5)
        risk_level = "Alto"
        reasons.append("Paquetes clave del escritorio o sistema dependen de este componente.")
    elif affected_projects or related_services:
        risk_score = min(84, 65 + len(affected_projects) * 7 + len(related_services) * 5)
        risk_level = "Alto"
        reasons.append(f"Vinculado a {len(affected_projects)} proyecto(s) y {len(related_services)} servicio(s).")
    elif len(rdeps) > 0 or len(transitive_rdeps) > 0 or len(extra_removed) > 0:
        risk_score = min(64, 42 + len(rdeps) * 6 + len(transitive_rdeps) * 3 + len(extra_removed) * 4)
        risk_level = "Moderado" if risk_score < 65 else "Alto"
        reasons.append(f"Tiene {len(rdeps)} dependientes inversos directos y {len(transitive_rdeps)} transitivos.")
    elif not rdeps_ok:
        risk_level = "Indeterminado"
        risk_score = 55 if origin_kind == "sistema" or sys_protected else 42
        reasons.append(dep_query["error"] or "Falló la consulta de dependencias; no se puede asumir bajo riesgo.")
    elif (
        pkg_info["identified"]
        and rdeps_ok
        and not sys_protected
        and sim.get("supported")
        and sim.get("ok")
        and sim.get("target_confirmed")
        and not sim.get("pending")
        and len(extra_removed) == 0
    ):
        risk_score = 12
        risk_level = "Bajo"
        reasons.append("Simulación APT sin dependientes ni proyectos afectados en las fuentes consultadas; no garantiza ausencia de efectos fuera de APT.")
        lim_list.append("La simulación APT solo cubre dependencias declaradas en dpkg/APT; scripts personales o archivos no empaquetados pueden requerirlo.")
    else:
        risk_level = "Indeterminado"
        if origin_kind == "sistema" or sys_protected:
            risk_score = 60
        elif not pkg_info["identified"]:
            risk_score = 35
            lim_list.append("No se pudo confirmar un paquete propietario único.")
        elif sim.get("pending"):
            risk_score = 28
            lim_list.append("Simulación de desinstalación pendiente de ejecutar.")
        else:
            risk_score = 38
            lim_list.append(sim.get("error") or "La simulación no pudo completarse.")
        reasons.append(lim_list[-1] if lim_list else "Evidencia insuficiente para clasificar como riesgo bajo.")

    limitations = " ".join(dict.fromkeys(x for x in lim_list if x))

    # Confianza y estado de verificación
    if pkg_info["identified"] and rdeps_ok and sim.get("ok") and sim.get("target_confirmed") and not sim.get("pending"):
        confidence = "Alta"
        verification_status = "Verificado"
    elif pkg_info["identified"] and rdeps_ok:
        confidence = "Media"
        verification_status = "Parcial"
    else:
        confidence = "Baja" if (n.get("path") or pkg_info["identified"]) else "No evaluable"
        verification_status = "Incompleto" if (pkg_info["identified"] and not rdeps_ok) else "Pendiente"

    # Asegurar columna risk_score en bases existentes
    cols = {x[1] for x in c.execute("PRAGMA table_info(risk_assessments)").fetchall()}
    if "risk_score" not in cols:
        c.execute("ALTER TABLE risk_assessments ADD COLUMN risk_score INTEGER NOT NULL DEFAULT 50")

    ts = now()
    c.execute(
        """INSERT OR REPLACE INTO risk_assessments(
            node_id, package_name, package_version, origin_kind, usage_freq,
            functional_importance, risk_level, risk_score, confidence, verification_status,
            protected, simulation_json, rdeps_json, reasons_json, limitations,
            rules_version, evaluated_at
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            node_id, pkg, ver, origin_kind, usage_freq,
            functional_importance, risk_level, risk_score, confidence, verification_status,
            1 if sys_protected else 0, dump(sim), dump(rdeps), dump(reasons),
            limitations, RULES_VERSION, ts,
        ),
    )

    return {
        "node_id": node_id,
        "package_name": pkg,
        "package_version": ver,
        "executable": pkg_info["executable"],
        "origin_kind": origin_kind,
        "usage_freq": usage_freq,
        "last_used": last_iso,
        "usage_origin": "Uso real observado" if last_iso else ("Fecha de instalación" if n.get("installed") else "Sin registro de uso"),
        "functional_importance": functional_importance,
        "risk_level": risk_level,
        "risk_score": risk_score,
        "confidence": confidence,
        "verification_status": verification_status,
        "protected": sys_protected,
        "manual_protected": manual_protected,
        "affected_projects": affected_projects,
        "related_services": related_services,
        "related_components": related_components,
        "direct_deps": direct_deps,
        "reverse_deps": rdeps,
        "transitive_reverse_deps": transitive_rdeps,
        "verify_cmd": verify_cmd,
        "simulation": sim,
        "reasons": reasons,
        "limitations": limitations,
        "evaluated_at": ts,
        "rules_version": RULES_VERSION,
    }


def set_protected(c, node_id: str, protected: bool) -> dict[str, Any]:
    r = row(c, node_id)
    if not r:
        raise ValueError(f"Componente inexistente: {node_id}")
    manual = json.loads(r["manual"])
    manual["protected"] = bool(protected)
    c.execute("UPDATE nodes SET manual=? WHERE id=?", (dump(manual), node_id))
    record(
        c, node_id, "Seguimiento",
        f"{'Protegido' if protected else 'Desprotegido'} · {r['name']}",
        "Estado de protección actualizado manualmente",
        origin="Manual",
    )
    c.execute("DELETE FROM risk_assessments WHERE node_id=?", (node_id,))
    return evaluate_component(c, node_id, run_simulation=False)


def list_risk_assessments(c, limit: int = 100) -> list[dict[str, Any]]:
    rows = c.execute(
        """SELECT ra.*, n.name, n.kind
           FROM risk_assessments ra
           JOIN nodes n ON n.id = ra.node_id
           ORDER BY ra.evaluated_at DESC
           LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


def get_risk_assessment(c, node_id: str) -> dict[str, Any] | None:
    r = c.execute(
        """SELECT ra.*, n.name, n.kind
           FROM risk_assessments ra
           JOIN nodes n ON n.id = ra.node_id
           WHERE ra.node_id = ?""",
        (node_id,),
    ).fetchone()
    return dict(r) if r else None
