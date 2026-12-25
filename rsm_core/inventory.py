"""Recolectores sin privilegios. Ningún proyecto inspeccionado se importa ni ejecuta."""

import configparser
import datetime
import json
import http.client
import socket
import os
import platform
import re
import shlex
import shutil
import stat
import subprocess
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from importlib.metadata import distributions
from pathlib import Path

import psutil

from rsm_core.store import (
    BASE,
    DB,
    HOME,
    ROOT,
    connect,
    dump,
    edge,
    get,
    node,
    now,
    put,
    record,
    row,
    write,
)

cancel = threading.Event()
job = {"busy": False}
_CACHED = {}


def run(*args, timeout=6):
    try:
        p = subprocess.run(
            args,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
            env=dict(os.environ, LC_ALL="C", SYSTEMD_COLORS="0"),
        )
        return p.stdout.strip() if p.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def text(p):
    try:
        return Path(p).read_text(errors="replace").strip()
    except OSError:
        return ""


def gb(n):
    return round(int(n) / 2**30, 2)


def ollama(path, payload=None):
    try:
        req = urllib.request.Request(
            "http://127.0.0.1:11434/api/" + path,
            data=dump(payload).encode() if payload else None,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.build_opener(
            urllib.request.ProxyHandler({}), urllib.request.HTTPRedirectHandler()
        ).open(req, timeout=2) as r:
            return json.load(r)
    except Exception:
        return {}


def hardware(add):
    board = "/sys/class/dmi/id/"
    add(
        "cpu",
        platform.processor() or "CPU",
        "Hardware",
        "Linux",
        desc=next(
            (
                l.split(":")[-1].strip()
                for l in text("/proc/cpuinfo").splitlines()
                if l.startswith("model name")
            ),
            "CPU",
        ),
        cores=psutil.cpu_count(),
        category="Procesador",
    )
    add(
        "board",
        text(board + "board_name") or "Placa base",
        "Hardware",
        "Linux",
        desc=text(board + "board_vendor"),
        category="Placa base",
    )
    add(
        "ram",
        "RAM",
        "Hardware",
        "Linux",
        desc=str(gb(psutil.virtual_memory().total)) + " GiB visibles",
        category="Memoria",
    )
    add(
        "os",
        platform.freedesktop_os_release()["PRETTY_NAME"],
        "Sistema",
        "Linux",
        version=platform.release(),
        desc=run("gnome-shell", "--version"),
        category="Distribución",
    )
    add(
        "users",
        "Usuarios y grupos",
        "Seguridad",
        "Linux",
        desc=run("id", "-un"),
        groups=run("id", "-Gn"),
        users=[
            x.split(":")[0]
            for x in text("/etc/passwd").splitlines()
            if x.count(":") >= 6 and 1000 <= int(x.split(":")[2]) < 65534
        ],
    )
    add(
        "firewall",
        "Firewall",
        "Seguridad",
        "Linux",
        desc="Comprobar reglas con permisos apropiados",
        command="sudo ufw status",
        verification="Por comprobar",
    )
    for i, line in enumerate(
        x
        for x in run("lspci").splitlines()
        if re.search("VGA compatible|3D controller|Display controller", x)
    ):
        path = Path("/sys/bus/pci/devices/0000:" + line.split()[0])
        v = text(path / "mem_info_vram_total")
        add(
            "gpu" + (str(i) if i else ""),
            line.split("[")[-1].split("]")[0],
            "Hardware",
            "Linux",
            category="Gráfica",
            desc=line,
            driver=(path / "driver").resolve().name,
            vram=str(gb(v)) + " GiB" if v else None,
        )
    for dev in json.loads(
        run("lsblk", "-Jb", "-e", "7", "-o", "NAME,TYPE,SIZE,MODEL,ROTA,MOUNTPOINT")
        or "{}"
    ).get("blockdevices", []):

        def disk(x, parent=""):
            key = "disk:" + x["name"]
            add(
                key,
                x["name"],
                "Hardware",
                "lsblk",
                desc=x["model"] or x["type"],
                category="Almacenamiento",
                size=gb(x["size"]) if x["size"] else None,
                path=x["mountpoint"] or "",
                parent=parent,
            )
            for part in x.get("children", []):
                disk(part, key)

        disk(dev)
    for p in Path("/sys/bus/usb/devices").glob("*/product"):
        if text(p):
            add(
                "usb:" + p.parent.name,
                text(p),
                "Hardware",
                "USB",
                category="Periféricos",
            )
    for p in (HOME / ".local/share/gnome-shell/extensions").glob("*/metadata.json"):
        add(
            "gnome:" + p.parent.name,
            p.parent.name,
            "Sistema",
            "GNOME",
            category="Extensiones",
            path=str(p.parent),
            modified=stamp(p),
        )
    for name, info in psutil.net_if_stats().items():
        add(
            "net:" + name,
            name,
            "Red",
            "Linux",
            execution="Activa" if info.isup else "Inactiva",
            desc=", ".join(
                a.address
                for a in psutil.net_if_addrs()[name]
                if a.family.name == "AF_INET"
            ),
            category="Wi-Fi" if name.startswith("wl") else "Interfaces",
        )


def stamp(path):
    return (
        datetime.datetime.fromtimestamp(path.stat().st_mtime)
        .astimezone()
        .isoformat(timespec="seconds")
    )


def packages(add):
    candidates = {}
    dates = {}
    logpath = Path("/var/log/dpkg.log")
    if logpath.is_file() and logpath.stat().st_size < 20000000:
        for line in text(logpath).splitlines():
            f = line.split()
            if len(f) >= 6 and f[2] == "install" and f[4] == "<none>":
                dates[f[3]] = f[0]
                dates[f[3].split(":")[0]] = f[0]
    for line in run("apt", "list", "--upgradable", timeout=15).splitlines():
        if "/" in line and len(line.split()) > 2:
            candidates[line.split("/")[0]] = line.split()[1]
    signature = tuple(
        Path(x).stat().st_mtime_ns
        for x in ("/var/lib/dpkg/status", "/var/lib/apt/lists")
        if Path(x).is_dir() or Path(x).is_file()
    )
    entries = _CACHED.get(signature) or run(
        "dpkg-query",
        "-W",
        "-f=${db:Status-Abbrev}|${binary:Package}|${Version}|${Section}|${Installed-Size}|${Depends}|${binary:Summary}\\n",
    )
    if entries:
        _CACHED.clear()
        _CACHED[signature] = entries
    if not entries:
        raise RuntimeError("dpkg no responde")
    for l in entries.splitlines():
        a = l.split("|", 6)
        if len(a) != 7 or not a[0].startswith("ii"):
            continue
        _, name, version, section, size, deps, desc = a
        add(
            "pkg:" + name,
            name,
            "Biblioteca" if "libs" in section else "Paquete",
            "dpkg",
            version=version,
            installed=dates.get(name),
            dateSource="dpkg.log" if name in dates else None,
            category=section,
            desc=desc,
            kib=size,
            depends=deps,
            available=candidates.get(name.split(":")[0]),
            updateSource="APT · índice local",
            command="apt policy " + name,
            install="Instalado",
        )
    snapupdates = {
        s.split()[0]: s.split()[1]
        for s in run("snap", "refresh", "--list").splitlines()[1:]
        if len(s.split()) > 2
    }
    flatupdates = {
        s.split()[0]: s.split()[1]
        for s in run(
            "flatpak",
            "remote-ls",
            "--cached",
            "--updates",
            "--columns=application,version",
        ).splitlines()
        if len(s.split()) > 1
    }
    for line in run("snap", "list").splitlines()[1:]:
        p = line.split()
        if len(p) >= 3:
            add(
                "snap:" + p[0],
                p[0],
                "Dependencia"
                if p[0].startswith(("core", "bare", "gnome-", "gtk-common", "snapd"))
                else "Aplicación",
                "Snap",
                available=snapupdates.get(p[0]),
                updateSource="Snap",
                version=p[1],
                install="Instalado",
                path="/snap/" + p[0],
            )
    for line in run(
        "flatpak", "list", "--app", "--columns=application,version"
    ).splitlines():
        p = line.split()
        if p:
            add(
                "flat:" + p[0],
                p[0],
                "Aplicación",
                "Flatpak",
                available=flatupdates.get(p[0]),
                updateSource="Flatpak local",
                version=p[1] if len(p) > 1 else "",
                install="Instalado",
            )
    for folder in [
        HOME / "Applications",
        HOME / "Descargas",
        HOME / ".local/bin",
        Path("/opt"),
    ]:
        for path in folder.glob("*.AppImage"):
            add(
                "image:" + str(path),
                path.stem,
                "Aplicación",
                "AppImage",
                path=str(path),
                modified=stamp(path),
            )


cats = {
    "Development": "Desarrollo",
    "Office": "Ofimática",
    "WebBrowser": "Navegadores",
    "Graphics": "Diseño gráfico",
    "AudioVideo": "Multimedia",
    "Game": "Videojuegos",
    "Network": "Comunicación",
    "System": "Administración",
    "Utility": "Productividad",
    "Security": "Seguridad",
    "Database": "Bases de datos",
}


def apps(add):
    owners = {}
    for line in run(
        "dpkg-query", "-S", "/usr/share/applications/*.desktop"
    ).splitlines():
        if ": " in line:
            pkg, path = line.split(": ", 1)
            owners[path] = pkg
    for base in [
        Path("/usr/share/applications"),
        Path("/usr/local/share/applications"),
        HOME / ".local/share/applications",
    ]:
        for f in base.glob("*.desktop"):
            try:
                cfg = configparser.ConfigParser(interpolation=None, strict=False)
                cfg.read(f)
                a = cfg["Desktop Entry"]
                if (
                    a.get("Type") != "Application"
                    or a.getboolean("Hidden", False)
                    or a.getboolean("NoDisplay", False)
                ):
                    continue
                name = a.get("Name[es]", a.get("Name", f.stem))
                cat = a.get("Categories", "").split(";")
                id = {
                    "local": "desktop",
                    "io.russel.Codex": "codex",
                    "russel-system-map": "map",
                    "google-antigravity-ide": "ide",
                }.get(f.stem, "app:" + f.stem)
                exe = shlex.split(a.get("Exec", ""))[0]
                add(
                    id,
                    name,
                    "Aplicación",
                    "Lanzador",
                    category=next(
                        (v for k, v in cats.items() if k in cat), "Otras aplicaciones"
                    ),
                    launcher=str(f),
                    exe=exe,
                    desc=a.get("Comment[es]", a.get("Comment", "")),
                    package=owners.get(str(f)),
                    path=shutil.which(exe) or str(f),
                    modified=stamp(f),
                )
            except (OSError, ValueError, KeyError, IndexError, configparser.Error):
                continue


def services(add):
    for user in [True, False]:
        cmd = ["systemctl"] + (["--user"] if user else [])
        flags = ["--type=service", "--no-legend", "--no-pager", "--plain"]
        units = {
            l.split()[0]: l.split()[1]
            for l in run(*cmd, "list-unit-files", *flags).splitlines()
            if len(l.split()) >= 2
        }
        scope = "Usuario" if user else "Sistema"
        for line in run(*cmd, "list-units", "--all", *flags).splitlines():
            p = line.split(None, 4)
            if len(p) < 4 or p[1] != "loaded" or "@" in p[0] and p[0] not in units:
                continue
            name = p[0]
            state = {
                "running": "En ejecución",
                "dead": "Detenido",
                "failed": "Error",
                "exited": "Finalizado",
            }.get(p[3], p[3])
            add(
                "unit:" + scope + ":" + name,
                name,
                "Servicio",
                "systemd " + scope,
                execution=state,
                boot=units.pop(name, ""),
                desc=p[-1],
                category=scope,
                command=" ".join(cmd) + " status " + name,
            )
        for name, boot in units.items():
            if "@" not in name:
                add(
                    "unit:" + scope + ":" + name,
                    name,
                    "Servicio",
                    "systemd " + scope,
                    boot=boot,
                    category=scope,
                    command=" ".join(cmd) + " status " + name,
                )


def models(add):
    tags = ollama("tags")
    ps = ollama("ps")
    loaded = {x["name"]: x for x in ps.get("models", [])}
    if "models" not in tags:
        raise RuntimeError("Ollama no responde")
    if "models" in tags:
        add(
            "ollama",
            "Ollama",
            "Aplicación",
            "Motor",
            path=shutil.which("ollama") or "",
            version=ollama("version").get("version"),
            execution="En ejecución",
            port=11434,
            category="IA",
            command="ollama list",
            install="Instalado",
        )
    for item in tags.get("models", []):
        if cancel.is_set():
            return
        name = item["name"]
        details = item["details"]
        info = ollama("show", {"model": name})
        add(
            "model:" + name,
            name,
            "Modelo",
            "Ollama",
            parent="ollama",
            size=gb(item["size"]),
            family=details["family"],
            params=details["parameter_size"],
            quant=details["quantization_level"],
            version=item["digest"][:12],
            capabilities=info.get("capabilities", []),
            execution=("Cargado" if name in loaded else "En reposo")
            if "models" in ps
            else "Desconocido",
            vram=gb(loaded[name]["size_vram"]) if name in loaded else None,
            install="Instalado",
            modified=item.get("modified_at"),
        )


def discover_projects(cfg, known):
    """Solo directorios de trabajo. No recorrer descargas ni ejecutar código."""
    import hashlib
    from itertools import islice
    roots = cfg.get("projectRoots", "~/Proyectos\n~/Projects\n~/Documentos/Proyectos").splitlines()
    for raw in roots[:24]:
        try:
            if not raw.strip() or not raw.strip().startswith(("/", "~/")):
                continue
            root = Path(raw.strip()).expanduser().resolve()
            if not root.is_relative_to(HOME) or root == HOME or any(
                s.startswith(".") or s in ("Downloads", "Descargas")
                for s in root.relative_to(HOME).parts
            ):
                continue
            children = list(islice(root.iterdir(), 500))
        except (OSError, RuntimeError, ValueError):
            continue
        for p in children:
            if (p in known or p.is_symlink() or not p.is_dir() or p.name.startswith(".")
                    or re.search(r"(?i)backup|respaldo|node_modules|__pycache__|^venv$", p.name)):
                continue
            manifests = [f for f in ("pyproject.toml","package.json","Cargo.toml","go.mod","pom.xml","CMakeLists.txt","requirements.txt") if (p/f).is_file()]
            if not manifests and not (p/".git").exists():
                continue
            known.add(p)
            key = "workspace:" + hashlib.sha256(str(p).encode()).hexdigest()[:24]
            family = next((f for f in cfg.get("projectFamilies", ["Personal","Trabajo"])
                           if re.match(re.escape(f)+r"($|[ _.-])", p.name, re.I)), "")
            yield key, p, dict(family=family, candidate=not (manifests and (p/".git").exists()),
                               technologies=", ".join(manifests))


def link_project_apps(c):
    projects = [node(r) for r in c.execute("select * from nodes where kind='Proyecto'")]
    roots = {Path(n["folder"]): n["id"] for n in projects if n.get("folder") and not n.get("missing")}
    for r in c.execute("select * from nodes where kind='Aplicación'"):
        n = node(r)
        if n.get("missing") or not n.get("launcher"):
            continue
        owner = n.get("project")
        if "project" not in n["manual"]:
            path = Path(n.get("path") or "").expanduser()
            owner = next((roots[p] for p in path.parents if p in roots), None)
            if n["id"] == "codex" and path == HOME/".local/bin/russel-codex":
                owner = "project:russel-codex"
        if owner:
            edge(c, owner, n["id"], "Genera aplicación")


def projects(add):
    extra = {"map": {"family": "Personal"}}
    paths = {
        "map": ROOT,
    }
    names = {
        "map": "Russel System Management",
    }
    with connect() as c:
        for r in c.execute('select * from nodes where source="Manual"'):
            n = node(r)
            if n["kind"] == "Proyecto" and str(n.get("path", "")).startswith(
                ("~/", "/")
            ):
                paths[n["id"]] = Path(n["path"]).expanduser()
                names[n["id"]] = n["name"]
        cfg = get(c, "config", {})
        known = set(paths.values())
        for key, path, meta in discover_projects(cfg, known):
            paths[key], names[key], extra[key] = path, path.name, meta
    launcher = HOME/".local/bin/russel-codex"
    if launcher.is_file() and not launcher.is_symlink():
        add("project:russel-codex", "Russel Codex", "Proyecto", "Proyecto",
            family="Russel", path=str(launcher), modified=stamp(launcher), technologies="Python · GTK · VTE")
    for key, p in paths.items():
        if (
            not p.is_absolute()
            or not p.is_dir()
            or not p.resolve().is_relative_to(HOME)
            or p.resolve() == HOME
            or any(s.startswith(".") for s in p.relative_to(HOME).parts)
        ):
            continue
        latest = stamp(p)
        for x in list(p.glob("*"))[:150]:
            if not x.name.startswith((".", "__")) and x.is_file():
                latest = max(latest, stamp(x))
        add(
            key,
            names[key],
            "Proyecto",
            "Proyecto"
            if key in extra
            else "Manual",
            path=str(p),
            folder=str(p),
            modified=latest,
            **extra.get(key, {}),
        )
        if extra.get(key, {}).get("candidate"):
            continue
        for env in [p / ".venv", p / ".audio", p / "venv"]:
            if not (env / "pyvenv.cfg").exists():
                continue
            eid = "env:" + str(env)
            add(eid, env.name, "Entorno", "Python", path=str(env), parent=key)
            for lib in env.glob("lib/python*/site-packages"):
                if not lib.resolve().is_relative_to(p.resolve()):
                    continue
                for dist in distributions(path=[str(lib)]):
                    if dist.name:
                        add(
                            eid + ":" + dist.name,
                            dist.name,
                            "Dependencia",
                            "pip",
                            version=dist.version,
                            parent=eid,
                            path=str(lib),
                        )
        for path in (
            p / "package.json",
            p / "frontend/package.json",
            p / "backend/package.json",
        ):
            if (
                path.is_file()
                and path.resolve().is_relative_to(p.resolve())
                and path.stat().st_size < 1000000
            ):
                cfg = json.loads(path.read_text())
                for name, req in {
                    **cfg.get("dependencies", {}),
                    **cfg.get("devDependencies", {}),
                }.items():
                    if not re.fullmatch(r"(@[\w.-]+/)?[\w.-]+", name) or ".." in name:
                        continue
                    loc = path.parent / "node_modules" / name / "package.json"
                    ver = (
                        json.loads(loc.read_text()).get("version")
                        if loc.is_file()
                        and loc.resolve().is_relative_to(p.resolve())
                        and loc.stat().st_size < 1000000
                        else None
                    )
                    add(
                        "npm:" + str(loc),
                        name,
                        "Dependencia",
                        "npm",
                        version=ver,
                        required=req,
                        parent=key,
                        path=str(loc),
                        install="Instalado" if ver else "No detectado",
                    )
    for folder in [HOME / ".local/bin", Path("/usr/local/bin")]:
        for x in folder.glob("*"):
            if (
                x.is_file()
                and os.access(x, os.X_OK)
                and x.name not in ["ollama", "codex", "russel-codex"]
            ):
                add(
                    "bin:" + str(x),
                    x.name,
                    "Herramienta",
                    "Manual local",
                    path=str(x),
                    modified=stamp(x),
                )
    for folder in [
        HOME,
        HOME / "Documentos",
        HOME / "Descargas",
        Path("/etc"),
        Path("/usr"),
        HOME / ".config",
        HOME / ".local/bin",
    ]:
        if folder.is_dir():
            add(
                "dir:" + str(folder),
                folder.name,
                "Directorio",
                "Linux",
                path=str(folder),
                permissions=stat.filemode(folder.stat().st_mode),
            )
    for d in (
        
        HOME / "Documentos/Russel-Desktop-Respaldos",
        HOME / ".local/share/russel-restauracion",
        BASE,
    ):
        if d.is_dir():
            for f in d.iterdir():
                if d == BASE and not f.name.startswith("map-"):
                    continue
                add(
                    "copy:" + str(f),
                    f.name,
                    "Respaldo",
                    "Local",
                    path=str(f),
                    modified=stamp(f),
                    verification="Por comprobar",
                )
    paths = {
        
        "db": ".local/share/local/local_memory.sqlite3",
        
        
        "piper": ".local/share/local/voice/es",
        "whisper": ".local/share/local/voice/small",
        
        "monitor": ".local/bin/linux-system-monitor.py",
        
        
        "access": ".codex/config.toml",
    }
    for id, path in paths.items():
        f = HOME / path
        if f.exists():
            add(
                id,
                id,
                "Componente",
                "Ruta",
                path=str(f),
                modified=stamp(f),
                install="Presente",
            )
    for folder in ():
        if (folder / "nvidia.py").is_file():
            add(
                "nvidia",
                "NVIDIA API",
                "Proveedor",
                "Código",
                path=str(folder / "nvidia.py"),
                parent="cloud",
                verification="Por comprobar",
            )
            if any("gemini" in text(f).lower() for f in folder.glob("*.py")):
                add(
                    "gemini",
                    "Gemini API",
                    "Proveedor",
                    "Código",
                    path=str(folder),
                    parent="cloud",
                    verification="Por comprobar",
                )
    add(
        "db-map",
        "SQLite · System Map",
        "Componente",
        "Ruta",
        path=str(DB),
        parent="map",
    )
    for file in list(ROOT.glob("*.py")) + list((ROOT / "rsm_core").glob("*.py")):
        if file.name not in ("v1.py", "__init__.py"):
            rel_name = str(file.relative_to(ROOT))
            add(
                "mapfile:" + file.name,
                rel_name,
                "Módulo",
                "Código",
                path=str(file),
                parent="map",
            )
    for sub in (
        "ui",
        "core",
        "providers",
        "memory",
        "database",
        "hardware",
        "learning",
        "voice",
        "profile",
    ):
        folder = ROOT / sub
        if any(x.name != "__init__.py" for x in folder.glob("*.py")):
            add(
                "module:" + sub,
                sub,
                "Módulo",
                "Código",
                path=str(folder),
                parent="desktop",
                modified=stamp(folder),
            )
    for folder in ():
        if folder.is_dir() and not folder.name.startswith("_"):
            add(
                "webmod:" + folder.name,
                folder.name,
                "Módulo",
                "Código",
                path=str(folder),
                parent="web",
                modified=stamp(folder),
            )


def live():
    procs = []
    ports = []
    for p in psutil.process_iter(
        ["name", "pid", "memory_info", "create_time"], ad_value=None
    ):
        x = p.info
        if x["memory_info"]:
            procs.append(
                dict(
                    name=x["name"] or "?",
                    pid=x["pid"],
                    mb=round(x["memory_info"].rss / 2**20, 1),
                    since=x["create_time"],
                )
            )
    for s in psutil.net_connections("inet"):
        if s.laddr and s.status == "LISTEN":
            ports.append(dict(port=s.laddr.port, address=s.laddr.ip, pid=s.pid))
    return {"processes": sorted(procs, key=lambda x: -x["mb"]), "ports": ports}


_last_cpu = None


def metrics():
    global _last_cpu
    times = psutil.cpu_times()
    current = (sum(times[:8]), times.idle + times.iowait)
    load = None
    if _last_cpu and current[0] > _last_cpu[0]:
        load = round(
            100 * (1 - (current[1] - _last_cpu[1]) / (current[0] - _last_cpu[0])), 1
        )
    else:
        try:
            load = round(float(psutil.cpu_percent(interval=0.05)), 1)
        except Exception:
            load = None
    _last_cpu = current
    mem = psutil.virtual_memory()
    swap = psutil.swap_memory()
    disk = psutil.disk_usage(HOME)
    gpu = {}
    for f in Path("/sys/class/drm").glob("card[0-9]*/device/mem_info_vram_total"):
        base = f.parent
        total = text(f)
        used = text(base / "mem_info_vram_used")
        if total and used and int(total):
            gpu = {
                "VRAM": round(int(used) * 100 / int(total), 1),
                "VRAM GiB": gb(used),
                "GPU": int(text(base / "gpu_busy_percent") or "-1"),
            }
    temps = {
        k: [t.current for t in v if t.current and -10 < t.current < 160]
        for k, v in psutil.sensors_temperatures().items()
    }
    return {
        "CPU": load,
        "MHz": round(psutil.cpu_freq().current) if psutil.cpu_freq() else None,
        "RAM": mem.percent,
        "RAM GiB": gb(mem.used),
        "Swap": swap.percent,
        "Disco": disk.percent,
        "Libre GiB": gb(disk.free),
        "Horas": round((time.time() - psutil.boot_time()) / 3600, 1),
        **gpu,
        "Temperaturas": temps,
    }


def usage(c, states=None):
    names = {p.info["name"] for p in psutil.process_iter(["name"])}
    current = time.time()
    for r in c.execute(
        "select * from nodes where kind in ('Aplicación','Modelo','Proyecto','Servicio','Herramienta')"
    ):
        n = node(r)
        if n.get("exclude") or n["source"] == "Manual":
            continue
        exe = Path(n.get("exe") or n.get("path") or "").name
        running = n.get("execution") in ("En ejecución", "Cargado") or (
            exe
            and exe not in ("env", "sh", "python", "python3", "bash", "flatpak", "java")
            and exe in names
        )
        if states is not None:
            if n["kind"] == "Servicio" or n["id"] in ("web", "ollama"):
                if n["id"] not in states:
                    continue
                running = states[n["id"]]
            if n["kind"] == "Modelo":
                if "models" not in states:
                    continue
                running = n["id"][6:] in states["models"]
        if n.get("missing"):
            continue
        if states is None and (
            n["kind"] == "Modelo"
            and n.get("execution") not in ("Cargado", "En reposo")
            or n["kind"] == "Servicio"
            and not n.get("execution")
        ):
            continue
        old = c.execute("select * from usage where node=?", (n["id"],)).fetchone()
        if running:
            delta = current - float(old["last"]) if old and old["active"] else 99999
            c.execute(
                "insert or replace into usage values(?,?,?,?,1)",
                (
                    n["id"],
                    current,
                    (old["n"] if old else 0) + int(delta > 600),
                    (old["seconds"] if old else 0)
                    + (max(0, delta) if delta <= 600 else 0),
                ),
            )
        elif old:
            c.execute("update usage set active=0 where node=?", (n["id"],))


def section(kind, source):
    if source in ("Docker", "Docker local"):
        return "Docker"
    return {
        "Hardware": "Hardware", "Servicio": "Servicios", "Red": "Redes",
        "Seguridad": "Seguridad", "Respaldo": "Seguridad",
        "Aplicación": "Aplicaciones", "Herramienta": "Aplicaciones",
        "Modelo": "Inteligencia artificial", "Proveedor": "Inteligencia artificial",
        "Proyecto": "Proyectos", "Módulo": "Proyectos", "Entorno": "Proyectos",
        "Dependencia": "Proyectos", "Directorio": "Archivos",
        "Componente": "Arquitectura",
    }.get(kind, "Sistema operativo")


def docker_get(path, endpoint):
    # Solo metadatos del motor local. Nunca usar un contexto remoto.
    conn = http.client.HTTPConnection("localhost", timeout=2)
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(2)
        sock.connect(str(path))
        conn.sock = sock
        conn.request("GET", endpoint)
        with conn.getresponse() as response:
            if response.status != 200:
                raise ValueError("Docker no disponible")
            data = response.read(8388609)
            if len(data) > 8388608:
                raise ValueError("Respuesta de Docker demasiado grande")
            return json.loads(data)


def docker(add):
    paths = [Path("/run/user") / str(os.getuid()) / "docker.sock", Path("/run/docker.sock")]
    path = next((p for p in paths if p.is_socket()), None)
    exe = shutil.which("docker")
    if not path and not exe:
        return
    add("docker-local", "Docker", "Herramienta", "Docker local",
        path=exe, category="Desarrollo", install="Instalado" if exe else "Detectado",
        connection="Sin confirmar")
    if not path:
        return
    version = docker_get(path, "/version")["Version"]
    add("docker-local", "Docker", "Herramienta", "Docker local",
        path=exe, category="Desarrollo", install="Instalado" if exe else "Detectado",
        connection="Conectado")
    add("docker-engine", "Docker Engine", "Componente", "Docker",
        version=version, parent="docker-local", execution="En ejecución")
    for endpoint, kind in [("/containers/json?all=1", "Contenedor"),
                           ("/images/json", "Imagen"), ("/volumes", "Volumen"),
                           ("/networks", "Red Docker")]:
        data = docker_get(path, endpoint)
        if kind == "Volumen":
            data = data["Volumes"] or []
        for obj in data:
            key = obj.get("Id") or obj["Name"]
            fields = {}
            if kind == "Contenedor":
                name = (obj.get("Names") or [key[:12]])[0].lstrip("/")
                fields = dict(desc=obj.get("Image"), execution=obj.get("State"),
                              imageId=obj.get("ImageID"))
            elif kind == "Imagen":
                name = ", ".join(obj.get("RepoTags") or [key[:20]])
                fields = dict(size=str(round(obj["Size"]/1048576, 1)) + " MiB")
            else:
                name = obj["Name"]
            add("docker:" + kind + ":" + key, name, kind, "Docker",
                parent="docker-engine", **fields)


def collect(fn):
    out = {}

    def add(id, name, k, s, **fields):
        out[id] = (name, k, s, fields)

    try:
        fn(add)
    except Exception as e:
        return {}, type(e).__name__
    return out, ""


def inventory():
    import fcntl

    with open(BASE / "inventory.lock", "w") as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            job.update(busy=False, phase="Ya hay otra revisión")
            return
        return _inventory()


def _inventory():
    start = time.monotonic()
    stamp0 = now()
    warnings = {}
    allitems = {}
    job.update(busy=True, phase="Recolectando", error="")
    try:
        with ThreadPoolExecutor(max_workers=3) as pool:
            funcs = [hardware, apps, packages, services, models, projects, docker]
            for f, (items, error) in zip(funcs, pool.map(collect, funcs)):
                if cancel.is_set():
                    return
                if error or (not items and f != docker):
                    warnings[f.__name__] = error or "Sin respuesta"
                for id, (name, k, s, a) in items.items():
                    if id in allitems:
                        a = allitems[id][3] | a
                    allitems[id] = (name, k, s, a)
        job.update(phase="Consolidando")
        with connect() as c:
            c.execute("begin immediate")
            first = not get(c, "sync")
            changes = {}
            for id, (name, k, s, a) in allitems.items():
                if cancel.is_set():
                    c.rollback()
                    return
                old = row(c, id)
                prev = json.loads(old["auto"]) if old else {}
                if s == "Ruta" and old:
                    name, k = old["name"], old["kind"]
                if id == "vpn":
                    k = "Red"
                if id in ("db", "piper", "whisper", "node", "voice", "api", "react"):
                    k = "Componente"
                if id == "access":
                    k = "Seguridad"
                if id == "backup":
                    k = "Respaldo"
                if id in ("map", "desktop", "web", "pc", "rub", "terminal"):
                    a["install"] = "Presente"
                if id in ("gpu", "cpu", "ram", "os", "board"):
                    a["install"] = "Detectado"
                if old and old["source"] == "V1" and old["kind"] == "Red":
                    k = "Red"
                if (
                    old
                    and k not in ("Dependencia", "Biblioteca", "Paquete")
                    and prev.get("doc")
                ):
                    a["doc"] = True
                if s in ("pip", "npm", "Ollama", "Motor") and prev.get(
                    "version"
                ) == a.get("version"):
                    for field in ("available", "published", "updateSource", "checked"):
                        if prev.get(field):
                            a[field] = prev[field]
                if id == "web":
                    a["execution"] = allitems.get(
                        "unit:Usuario:local-server.service", ("", "", "", {})
                    )[3].get("execution", "Por comprobar")
                    a["port"] = next(
                        (
                            p["port"]
                            for p in live()["ports"]
                            if p["port"] in (8765, 8787)
                        ),
                        None,
                    )
                if id == "vpn":
                    client = Path(shutil.which("tailscale") or "/usr/bin/tailscale")
                    if client.exists():
                        sock = (
                            Path(os.getenv("XDG_RUNTIME_DIR", "/nonexistent"))
                            / "local.sock"
                        )
                        data = run(
                            str(client),
                            "--socket=" + str(sock),
                            "status",
                            "--json",
                            timeout=2,
                        )
                        status = json.loads(data or "{}").get("BackendState")
                        a["connection"] = {
                            "Running": "Conectado",
                            "NeedsLogin": "Pendiente de acceso",
                            "Stopped": "Detenido",
                        }.get(status, "Sin confirmar")
                    a["execution"] = allitems.get(
                        "unit:Usuario:local-vpn.service", ("", "", "", {})
                    )[3].get("execution", "Por comprobar")
                if id == "cpu":
                    name = "CPU"
                if id == "desktop" and a.get("exe"):
                    a["category"] = "Inteligencia artificial"
                if id == "vpn":
                    a["category"] = "Redes"
                if id == "map":
                    a["category"] = "Administración"
                if k == "Modelo" and a.get("capabilities"):
                    a["category"] = (
                        "Visión"
                        if "vision" in a["capabilities"]
                        else "Razonamiento"
                        if "thinking" in a["capabilities"]
                        else "Chat"
                    )
                if k == "Proyecto" and a.get("modified"):
                    a["evidence"] = (
                        "Metadatos del directorio y archivos de primer nivel"
                    )

                if id == "access":
                    import tomllib

                    try:
                        a["sandbox"] = tomllib.loads(
                            text(HOME / ".codex/config.toml")
                        ).get("sandbox_mode")
                    except ValueError:
                        pass
                if s in ("dpkg", "Flatpak", "Snap"):
                    a["checked"] = stamp0[:10]
                if a.get("package") and "pkg:" + a["package"] in allitems:
                    pkg = allitems["pkg:" + a["package"]][3]
                    for x in (
                        "install",
                        "installed",
                        "version",
                        "available",
                        "updateSource",
                        "checked",
                        "dateSource",
                    ):
                        a[x] = pkg.get(x)
                if a.get("available"):
                    a["updateSeen"] = (
                        prev.get("updateSeen", stamp0)
                        if prev.get("available") == a["available"]
                        else stamp0
                    )
                if id == "ollama":
                    a["executable"] = a.get("path")
                if k == "Servicio" and name in (
                    "ollama.service",
                    "local-server.service",
                ):
                    a["port"] = next(
                        (
                            x["port"]
                            for x in live()["ports"]
                            if x["port"]
                            == (11434 if name == "ollama.service" else 8765)
                        ),
                        None,
                    )

                if (
                    k in ("Aplicación", "Proyecto", "Modelo", "Herramienta")
                    and (not old or first)
                    and not (old and old["source"] == "V1")
                ):
                    a["doc"] = True
                change = None
                if not old:
                    change = "Descubierto"
                elif s == "Docker" and not prev.get("missing") and (
                    prev.get("execution") != a.get("execution") or old["name"] != name
                ):
                    change = "Estado modificado"
                elif prev.get("missing"):
                    change = "Detectado de nuevo"
                elif (
                    prev.get("version")
                    and a.get("version")
                    and prev["version"] != a["version"]
                ):
                    change = "Versión modificada"
                elif (
                    k == "Proyecto"
                    and prev.get("modified")
                    and a.get("modified") != prev["modified"]
                ):
                    change = "Cambio de proyecto"
                elif (
                    k == "Servicio"
                    and a.get("execution") == "Error"
                    and prev.get("execution") != "Error"
                ):
                    change = "Error de servicio"
                elif k == "Hardware" and any(
                    prev.get(x) and prev[x] != a.get(x)
                    for x in ("desc", "vram", "size")
                ):
                    change = "Cambio de hardware"
                if not old and a.get("installed") == stamp0[:10]:
                    change = "Instalación registrada"
                write(c, id, name, k, s, a, stamp=stamp0)
                if change and not first:
                    if (
                        k
                        in (
                            "Paquete",
                            "Biblioteca",
                            "Dependencia",
                            "Módulo",
                            "Servicio", "Imagen", "Contenedor", "Red Docker", "Volumen",
                        )
                        and change != "Error de servicio"
                    ):
                        changes.setdefault((s, change, section(k, s)), []).append(name)
                    elif change == "Cambio de proyecto":
                        record(
                            c,
                            id,
                            "Inventario",
                            name + " · " + change,
                            "Actividad de archivos, sin inferir la funcionalidad.",
                            section="Proyectos",
                            key="project-change-" + id + stamp0[:10],
                        )
                    else:
                        record(
                            c,
                            id,
                            "Inventario",
                            name + " · " + change,
                            str(prev.get("version") or "")
                            + " → "
                            + str(a.get("version") or "")
                            if a.get("version")
                            else s,
                            section=section(k, s),
                            origin=s,
                        )
            sources = {x[2] for x in allitems.values()}
            if "docker" not in warnings:
                sources.add("Docker local")
                if "docker-local" not in allitems:
                    sources.add("Docker")
                elif "docker-engine" not in allitems:
                    warnings["docker"] = "Motor inaccesible. Se conserva el último inventario."
            if "models" not in warnings:
                sources.add("Ollama")
            if "packages" not in warnings:
                sources.add("AppImage")
            if "projects" not in warnings:
                sources.update(["npm", "pip", "Python"])
            for r in c.execute("select * from nodes"):
                if (
                    r["id"] in allitems
                    or r["source"] not in sources
                    or r["source"] == "Manual"
                ):
                    continue
                a = json.loads(r["auto"])
                if a.get("missing"):
                    continue
                a.update(
                    missing=True, execution="Sin confirmar", install="No detectado"
                )
                a.pop("available", None)
                write(c, r["id"], r["name"], r["kind"], r["source"], a)
                changes.setdefault((r["source"], "Ya no detectado", section(r["kind"], r["source"])), []).append(
                    r["name"]
                )
            for (s, action, area), names in changes.items():
                record(
                    c,
                    None,
                    "Inventario",
                    f"{s} · {action} ({len(names)})",
                    ", ".join(names),
                    origin=s,
                    section=area,
                )
            rebuild = (
                first
                or get(c, "nPkg") != sum(1 for x in allitems.values() if x[2] == "dpkg")
                or any(k[0] == "dpkg" for k in changes)
            )
            if rebuild:
                put(c, "nPkg", sum(1 for x in allitems.values() if x[2] == "dpkg"))
            if allitems and not warnings:
                c.execute(
                    "delete from edges where proof='Detectada' and kind!='Depende de'"
                )
                if rebuild:
                    c.execute(
                        "delete from edges where proof='Detectada' and kind='Depende de'"
                    )
            for id, (_, k, s, a) in allitems.items():
                if s == "Docker" and a.get("imageId"):
                    edge(c, id, "docker:Imagen:" + a["imageId"], "Utiliza")
                if a.get("parent"):
                    edge(c, a["parent"], id, "Ejecuta" if k == "Modelo" else "Contiene")
                if a.get("package"):
                    edge(c, id, "pkg:" + a["package"], "Está instalado en")
                if rebuild and k in ("Biblioteca", "Paquete"):
                    for dep in a.get("depends", "").split(","):
                        if "|" in dep:
                            continue
                        dep = dep.strip().split(" ")[0].split(":")[0]
                        if dep:
                            edge(
                                c,
                                id,
                                "pkg:" + dep
                                if "pkg:" + dep in allitems
                                else "pkg:" + dep + ":amd64",
                                "Depende de",
                            )
            for a, b, t in [
                ("api", "webmod:routes", "Contiene"),
                ("web", "api", "Utiliza"),
                ("web", "unit:Usuario:local-server.service", "Utiliza"),
                ("vpn", "unit:Usuario:local-vpn.service", "Utiliza"),
                ("ollama", "unit:Sistema:ollama.service", "Utiliza"),
                ("desktop", "module:providers", "Contiene"),
                ("map", "db-map", "Almacena información en"),
            ]:
                edge(c, a, b, t, "Inferida")
            link_project_apps(c)
            if first:
                record(
                    c,
                    "map",
                    "Inventario",
                    "Línea base de V2",
                    str(len(allitems))
                    + " componentes detectados. No equivale a instalaciones de hoy.",
                )
            usage(c)
            put(
                c,
                "sync",
                dict(
                    time=stamp0,
                    warnings=warnings,
                    seconds=round(time.monotonic() - start, 2),
                    count=len(allitems),
                ),
            )
    except Exception as exc:
        job["error"] = type(exc).__name__
        raise
    finally:
        job.update(busy=False, phase="Cancelado" if cancel.is_set() else "Listo")


def observe_workspaces():
    with connect() as c:
        cfg = get(c, "config", {})
        known = {Path(n["path"]).expanduser() for n in
                 (node(r) for r in c.execute("select * from nodes where kind='Proyecto'"))
                 if n.get("path") and not n.get("missing")}
        found = list(discover_projects(cfg, known))
        if not found:
            return
        c.execute("begin immediate")
        for key, path, meta in found:
            write(c, key, path.name, "Proyecto", "Proyecto",
                  dict(meta, path=str(path), folder=str(path), modified=stamp(path), install="Presente"))
            record(c, key, "Inventario", "Proyecto por confirmar" if meta["candidate"] else "Proyecto detectado",
                   path.name, section="Proyectos", origin="Carpetas de trabajo")
        link_project_apps(c)


def observe():
    """Una muestra visible. Los servicios o modelos sin respuesta no se dan por activos."""
    observe_workspaces()
    states = {}
    ps = ollama("ps")
    for user in (True, False):
        result = run(
            "systemctl",
            *(["--user"] if user else []),
            "list-units",
            "--type=service",
            "--all",
            "--plain",
            "--no-legend",
            "--no-pager",
        )
        for line in result.splitlines():
            f = line.split()
            if len(f) > 3:
                states["unit:" + ("Usuario" if user else "Sistema") + ":" + f[0]] = (
                    f[3] == "running"
                )
    if "models" in ps:
        states["ollama"] = True
        states["models"] = {m["name"] for m in ps["models"]}
    if "unit:Usuario:local-server.service" in states:
        states["web"] = states["unit:Usuario:local-server.service"]
    with connect() as c:
        c.execute("begin immediate")
        usage(c, states)
