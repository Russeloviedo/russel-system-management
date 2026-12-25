from rsm_core import chat
import ctypes
import datetime
import json
import mimetypes
import os
import re
import resource
import secrets
import shutil
import signal
import stat
import subprocess
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from rsm_core.inventory import cancel, inventory, job, live, metrics, observe, run
from rsm_core.devices import device_detail, get_current_boot_id, list_devices, scan_live_devices
from rsm_core.incidents import (
    SEVERITIES,
    build_human_diagnosis,
    incident_detail,
    list_incidents,
    mark_reviewed,
    register_solution,
    reverify_incident,
    save_config as save_incident_config,
    scan_incidents,
    start_background_monitor,
    summary_data as incident_summary,
    update_incident_state,
)
from rsm_core.store import (
    BASE,
    HOME,
    ROOT,
    backup,
    connect,
    dump,
    export,
    init,
    node,
    now,
    record,
    records,
    restore,
    row,
    uid,
)
from rsm_core.tracking import context, diagnosis, periodic, report, state, update
from rsm_core.versions import check_version

PORT = 18763
HOST = f"127.0.0.1:{PORT}"
TOKEN = secrets.token_urlsafe(32)
READ = secrets.token_urlsafe(32)
tickets = {}

scanlock = threading.Lock()


def startscan():
    if not scanlock.acquire(False):
        return False
    cancel.clear()
    job.update(busy=True)

    def worker():
        try:
            inventory()
            if not cancel.is_set():
                periodic()
        finally:
            scanlock.release()

    threading.Thread(target=worker, daemon=True).start()
    return True


def safe(p):
    p = Path(p).expanduser()
    if not p.is_absolute() or p.anchor != "/" or ".." in p.parts:
        raise ValueError("Ruta absoluta requerida")
    for f in [p, *p.parents]:
        if (
            f.is_symlink()
            or f.name
            in (
                ".ssh",
                ".gnupg",
                ".pki",
                ".password-store",
                "keyrings",
                ".aws",
                "credentials",
            )
            or str(f)
            in ("/sys", "/proc", "/dev", "/run", "/root", "/boot", "/lost+found")
        ):
            raise ValueError("Ruta excluida")
    return p


def files(p, offset):
    p = safe(p)
    hidden = {
        "credentials.json",
        "auth.json",
        "Cookies",
        ".env",
        "id_rsa",
        "id_ed25519",
        "Login Data",
    }

    def visible(f):
        return (
            f.name not in hidden
            and not f.name.endswith((".key", ".pem", ".p12"))
            and f.name
            not in (".ssh", ".gnupg", ".aws", ".pki", ".password-store", "keyrings")
            and str(f) not in ("/sys", "/proc", "/dev", "/run", "/root")
        )

    out = []
    with os.scandir(p) as it:
        entries = sorted(
            (x for x in it if visible(x)),
            key=lambda f: (not f.is_dir(follow_symlinks=False), f.name.lower()),
        )
    for f in entries[offset : offset + 100]:
        try:
            st = f.stat(follow_symlinks=False)
            m = st.st_mode
            k = (
                "Enlace"
                if stat.S_ISLNK(m)
                else "Carpeta"
                if stat.S_ISDIR(m)
                else "Ejecutable"
                if m & 0o111
                else "Configuración"
                if f.name.endswith((".conf", ".ini", ".toml", ".json", ".yaml", ".cfg"))
                else "Archivo"
            )
            out.append(
                dict(
                    name=f.name,
                    path=f.path,
                    kind=k,
                    permissions=stat.filemode(m),
                    modified=datetime.datetime.fromtimestamp(st.st_mtime).isoformat(
                        timespec="seconds"
                    ),
                    size=st.st_size,
                )
            )
        except OSError:
            continue
    return dict(items=out, total=len(entries), path=str(p))


def detail(c, id):
    n = node(row(c, id))
    edges = [
        dict(x)
        for x in c.execute(
            "select e.*,l.name as src,r.name as dst from edges e join nodes l on l.id=e.a join nodes r on r.id=e.b where e.a=? or e.b=? limit 300",
            (id, id),
        )
    ]
    return dict(component=n, links=edges, logs=records(c, "node=?", (id,), 100))


def lookup(c, p):
    q = p.get("q", "").strip()
    where = []
    args = []
    for k in ["source", "kind"]:
        if p.get(k):
            where.append(k + "=?")
            args.append(p[k])
    if q:
        where.append(
            "(id in (select id from search where search match ?) or name like ?)"
        )
        args.extend(['"' + q.replace('"', '""') + '"*', "%" + q + "%"])
    if p.get("pkg"):
        where.append("kind in ('Biblioteca','Paquete','Dependencia')")
    if p.get("updated"):
        where.append("json_extract(auto,'$.available') is not null")
    w = " and ".join(where) or "1"
    return dict(
        items=[
            node(r)
            for r in c.execute(
                "select * from nodes where "
                + w
                + " order by name collate nocase limit 60 offset ?",
                (*args, int(p.get("offset", 0))),
            )
        ],
        total=c.execute("select count(*) from nodes where " + w, args).fetchone()[0],
    )


def query(op, p):
    with connect() as c:
        if op == "context":
            return context(c, p["node"])
        if op == "lookup":
            return lookup(c, p)
        if op == "detail":
            return detail(c, p["node"])
        if op == "alerts":
            return state(c)["alerts"]
        if op == "tasks":
            return records(
                c,
                "kind='Tarea' and (? is null or node=? or json_extract(body,'$.project')=?)",
                (p.get("node"), p.get("node"), p.get("node")),
                60,
                int(p.get("offset", 0)),
            )
        if op == "filesFor":
            info = node(row(c, p["node"]))
            path = Path(info.get("folder") or info.get("path", "")).expanduser()
            if (
                info.get("kind") != "Proyecto"
                or info.get("source") not in ("Proyecto", "Manual")
                or not path.is_absolute()
                or not path.is_relative_to(HOME)
                or path == HOME
            ):
                raise ValueError("Solo directorios registrados de proyectos")
            return files(str(path), int(p.get("offset", 0)))

        if op == "diagnosis":
            return diagnosis(c)
        if op == "logs":
            filters = []
            args = []
            for field in ("node", "kind"):
                if p.get(field):
                    filters.append(field + "=?")
                    args.append(p[field])
            if p.get("q"):
                filters.append("body like ?")
                args.append("%" + p["q"] + "%")
            if p.get("since"):
                filters.append("time>=?")
                args.append(p["since"])
            return records(
                c, " and ".join(filters) or "1", args, 60, int(p.get("offset", 0))
            )
        if op == "report":
            return report(c, p.get("period", "Semana"), p.get("end"))
        if op == "incidentsSummary":
            return incident_summary(c)
        if op == "incidentsList":
            return list_incidents(c, p)
        if op == "incidentDetail":
            return incident_detail(c, p["id"])
        if op == "devicesList":
            return list_devices(c)
        if op == "deviceDetail":
            return device_detail(c, p["id"])
        if op == "rceClassify":
            from rsm_core.context_engine import classify_component
            return classify_component(c, p.get("target") or p.get("node") or p)
        if op == "rceQuestions":
            from rsm_core.context_engine import generate_questions
            return generate_questions(c, p.get("target") or p.get("node") or p, depth=p.get("depth", "avanzado"), provider=str(p.get("provider") or "ollama"), demo=bool(p.get("demo")))
        if op == "rceContext":
            from rsm_core.context_engine import collect_context
            return collect_context(
                c,
                p.get("target") or p.get("node") or p,
                depth=p.get("depth", "avanzado"),
                question=str(p.get("question") or ""),
                redact_sensitive=bool(p.get("redact")),
                provider=str(p.get("provider") or "ollama"),
                enabled_groups=p.get("enabled_groups"),
                question_id=str(p.get("question_id") or ""),
                demo=bool(p.get("demo")),
            )
        if op == "rcePrompt":
            from rsm_core.context_engine import build_prompt
            return build_prompt(
                c,
                p.get("target") or p.get("node") or p,
                question=str(p.get("question") or ""),
                depth=p.get("depth", "avanzado"),
                redact_sensitive=bool(p.get("redact")),
                provider=str(p.get("provider") or "ollama"),
                enabled_groups=p.get("enabled_groups"),
                question_id=str(p.get("question_id") or ""),
                demo=bool(p.get("demo")),
            )
        if op == "impact":
            return [
                dict(r)
                for r in c.execute(
                    """with recursive depend(id,depth,path) as (select ?,0,'|'||?||'|' union all
    select a,depth+1,path||a||'|' from edges join depend on b=id where depth<4 and instr(path,'|'||a||'|')=0 limit 2000)
    select nodes.name,nodes.id,min(depth) as level from depend join nodes using(id) where depth>0 group by nodes.id order by level limit 120""",
                    (p["node"], p["node"]),
                )
            ]
        raise ValueError("Consulta no disponible")


readonly = {
    "tasks",
    "filesFor",
    "context",
    "lookup",
    "detail",
    "alerts",
    "diagnosis",
    "logs",
    "report",
    "impact",
    "incidentsSummary",
    "incidentsList",
    "incidentDetail",
    "devicesList",
    "deviceDetail",
    "rceClassify",
    "rceQuestions",
    "rceContext",
    "rcePrompt",
}


def dir_snapshot(path):
    try:
        with os.scandir(path) as it:
            return {e.name: ("dir" if e.is_dir(follow_symlinks=False) else "file") for e in it}
    except OSError:
        return {}


def term_context(cwd, prev_cwd=""):
    p = Path(cwd)
    if not p.is_dir():
        p = ROOT
    dirs, reg_files = [], []
    try:
        with os.scandir(p) as it:
            for e in sorted(it, key=lambda x: x.name.lower()):
                if e.name.startswith("."):
                    continue
                if e.is_dir(follow_symlinks=False):
                    dirs.append(e.name)
                else:
                    reg_files.append(e.name)
    except OSError:
        pass
    return {
        "cwd": str(p),
        "prevCwd": prev_cwd,
        "parent": str(p.parent) if p != p.parent else "",
        "home": str(HOME),
        "dirs": dirs[:20],
        "files": reg_files[:20],
        "practiceDir": "/tmp/practica-rsm",
    }


def term_candidates(prefix, cwd, dirs_only=False, commands=False):
    names = set()
    if commands:
        for d in os.environ.get("PATH", "").split(":"):
            if d and Path(d).is_dir():
                try:
                    with os.scandir(d) as it:
                        for entry in it:
                            if not entry.name.startswith("."):
                                names.add(entry.name)
                except OSError:
                    pass
    base = Path(cwd)
    sub = ""
    if "/" in prefix:
        parent, sub = prefix.rsplit("/", 1)
        cand_dir = Path(parent or "/").expanduser()
        if not cand_dir.is_absolute():
            cand_dir = base / cand_dir
    else:
        cand_dir = base
        sub = prefix
    if cand_dir.is_dir():
        try:
            with os.scandir(cand_dir) as it:
                for entry in it:
                    if entry.name.startswith(".") and not sub.startswith("."):
                        continue
                    if dirs_only and not entry.is_dir():
                        continue
                    label = (prefix[: len(prefix) - len(sub)] if "/" in prefix else "") + entry.name
                    if entry.is_dir():
                        label += "/"
                    names.add(label)
        except OSError:
            pass
    return sorted(names)


def term_suggest(cmd, cwd, code):
    import difflib
    import shlex

    try:
        parts = shlex.split(cmd)
    except ValueError:
        parts = cmd.split()
    if not parts:
        return []
    first = parts[0]
    if code == 127:
        cmds = term_candidates("", cwd, commands=True)
        hits = difflib.get_close_matches(first, cmds, n=5, cutoff=0.45)
        rest = (" " + " ".join(parts[1:])) if len(parts) > 1 else ""
        return [h + rest for h in hits]
    target = parts[-1] if len(parts) > 1 else ""
    if not target or target.startswith("-"):
        return []
    dirs_only = first == "cd"
    local = term_candidates("", cwd, dirs_only=dirs_only)
    low = {x.rstrip("/").lower(): x for x in local}
    hits = [low[m] for m in difflib.get_close_matches(target.rstrip("/").lower(), list(low), n=4, cutoff=0.4)]
    for k, v in low.items():
        if target.lower() in k and v not in hits:
            hits.append(v)
    out = [" ".join([*parts[:-1], h]) for h in hits[:4]]
    if Path(cwd) != HOME:
        home_items = term_candidates("", str(HOME), dirs_only=dirs_only)
        hlow = {x.rstrip("/").lower(): x for x in home_items}
        for m in difflib.get_close_matches(target.rstrip("/").lower(), list(hlow), n=3, cutoff=0.45):
            full = " ".join([*parts[:-1], "~/" + hlow[m]])
            if full not in out:
                out.append(full)
    return out[:6]


def inactive_files(scripts=False, home=None, now=None, limit=20000, include_recent=False):
    """Read metadata only. Never follow links or traverse other filesystems."""
    home = home or Path.home()
    cutoff = (time.time() if now is None else now) - 30 * 86400
    roots = ["Documentos", "Escritorio", "Descargas", "Documents", "Desktop", "Downloads"]
    roots += ["Proyectos", "Projects", "bin"] if scripts else [
        "Imágenes", "Vídeos", "Música", "Pictures", "Videos", "Music"]
    skip = {"node_modules", "__pycache__", "venv", "env", "dist", "build", "site-packages"}
    rows, incomplete = [], False
    device = home.stat().st_dev
    pending = [home / name for name in roots] + [home]
    while pending and limit > 0:
        folder = pending.pop()
        try:
            info = folder.lstat()
            if not stat.S_ISDIR(info.st_mode) or info.st_dev != device:
                continue
            with os.scandir(folder) as entries:
                for entry in entries:
                    if limit <= 0:
                        incomplete = True
                        break
                    limit -= 1
                    if entry.name.startswith(".") or entry.name in skip:
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        if folder != home:
                            pending.append(Path(entry.path))
                        continue
                    ext = Path(entry.name).suffix.lower()
                    if (ext in {".py", ".pyw", ".sh", ".appimage"}) != scripts:
                        continue
                    if ext in {".pem", ".key", ".p12", ".pfx", ".kdbx", ".desktop"}:
                        continue
                    st = entry.stat(follow_symlinks=False)
                    if not stat.S_ISREG(st.st_mode) or st.st_dev != device:
                        continue
                    if scripts and (entry.name.startswith(("__", "test_")) or
                                    entry.name in {"setup.py", "conftest.py"}):
                        continue
                    if include_recent or max(st.st_atime, st.st_mtime, st.st_ctime) <= cutoff:
                        rows.append(dict(path=entry.path, name=entry.name, size=st.st_size,
                                         last=max(st.st_atime, st.st_mtime, st.st_ctime)))
        except FileNotFoundError:
            continue
        except OSError:
            incomplete = True
    rows.sort(key=lambda item: (item["last"], item["path"]))
    return dict(rows=rows, partial=incomplete or bool(pending))


_DESTRUCTIVE_PATTERNS = (
    (re.compile(r"(^|[;&|\s])rm\s+-[a-zA-Z]*[rf][a-zA-Z]*\b", re.I), "Eliminación recursiva o forzada de archivos (rm -r / rm -f)."),
    (re.compile(r"(^|[;&|\s])(mkfs(\.\w+)?|wipefs|fdisk|parted|gdisk)\b", re.I), "Operación sobre particiones o formato de disco."),
    (re.compile(r"(^|[;&|\s])dd\s+.*of=/dev/", re.I), "Escritura directa a un dispositivo de bloques."),
    (re.compile(r">\s*/dev/(sd|nvme|mmcblk|vd|hd)", re.I), "Redirección destructiva hacia un dispositivo de almacenamiento."),
    (re.compile(r"(^|[;&|\s])(shutdown|reboot|poweroff|halt)\b", re.I), "Apagado o reinicio del sistema."),
    (re.compile(r"(^|[;&|\s])(chmod|chown)\s+-R\b", re.I), "Cambio recursivo de permisos o propietario."),
    (re.compile(r"(^|[;&|\s])apt(-get)?\s+(remove|purge|autoremove)\b", re.I), "Desinstalación de paquetes del sistema."),
    (re.compile(r":\(\)\s*\{\s*:\|\s*:\s*&\s*\}\s*;\s*:"), "Bomba fork (saturación de procesos)."),
)

_SANDBOX_FORBIDDEN_RE = re.compile(
    r"(^|[;&|\s])(sudo|su|pkexec|doas|shutdown|reboot|poweroff|halt|mkfs|fdisk|parted|wipefs|dd|ln|chroot|mount|umount)\b",
    re.I,
)


def _check_bwrap_available() -> bool:
    if not shutil.which("bwrap"):
        return False
    try:
        r = subprocess.run(
            [
                "bwrap",
                "--ro-bind", "/usr", "/usr",
                "--ro-bind", "/bin", "/bin",
                "--ro-bind", "/lib", "/lib",
                *(["--ro-bind", "/lib64", "/lib64"] if Path("/lib64").exists() else []),
                "--unshare-net",
                "--die-with-parent",
                "/bin/bash", "-c", "exit 0",
            ],
            capture_output=True,
            timeout=2,
        )
        return r.returncode == 0
    except Exception:
        return False


_BWRAP_OK: bool | None = None


def _purge_sandbox_links(sandbox_root: Path) -> None:
    """Elimina cualquier symlink o hardlink dentro del sandbox para impedir escapes."""
    for root_dir, dirs, files in os.walk(sandbox_root, followlinks=False):
        for name in dirs + files:
            p = Path(root_dir) / name
            try:
                st = p.lstat()
                if stat.S_ISLNK(st.st_mode) or (stat.S_ISREG(st.st_mode) and st.st_nlink > 1):
                    p.unlink(missing_ok=True)
            except OSError:
                pass


def _term_sandbox_root() -> Path:
    root = BASE / "term_sandbox"
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    (root / "tmp").mkdir(mode=0o700, exist_ok=True)
    readme = root / "LEEME.md"
    if not readme.exists():
        readme.write_text(
            "# Entorno de práctica aislado\n"
            "Este directorio es un espacio temporal seguro.\n"
            "Tus archivos personales y del sistema están protegidos.\n",
            encoding="utf-8",
        )
    notes = root / "notas"
    notes.mkdir(exist_ok=True)
    sample = notes / "ejemplo.txt"
    if not sample.exists():
        sample.write_text("Archivo de prueba en el entorno aislado.\n", encoding="utf-8")
    return root


def _inside_sandbox(path: Path, sandbox_root: Path) -> bool:
    try:
        return path.resolve().is_relative_to(sandbox_root.resolve())
    except OSError:
        return False


def _validate_sandbox_command(cmd: str, cwd: Path, sandbox_root: Path) -> str | None:
    if _SANDBOX_FORBIDDEN_RE.search(cmd):
        return "Comando de administración o privilegios bloqueado en modo educativo/aislado."
    if "~" in cmd or "$HOME" in cmd or "${HOME}" in cmd:
        # En sandbox HOME apunta al sandbox; aun así bloqueamos referencias explícitas a rutas del sistema/usuario
        pass
    for m in re.finditer(r"(?<![A-Za-z0-9_.-])(/(?:home|root|etc|var|usr|opt|boot|proc|sys|dev|run|mnt|media|srv|tmp)(?:/[^\s;&|'\"]*)?)", cmd):
        p = Path(m.group(1))
        if not _inside_sandbox(p, sandbox_root):
            # Permitir lectura explícita únicamente a /dev/null
            if str(p) == "/dev/null":
                continue
            return f"Acceso fuera del entorno aislado bloqueado ({m.group(1)}). Usa rutas relativas dentro del sandbox."
    if ".." in cmd:
        # Verificar que ningún '..' en tokens de ruta escape de sandbox_root
        for tok in re.split(r"[\s;&|]+", cmd):
            if ".." in tok and not tok.startswith("-"):
                cand = (cwd / tok.strip("'\"")).resolve()
                if not _inside_sandbox(cand, sandbox_root):
                    return "Navegación fuera del directorio aislado bloqueada."
    return None


def _sandbox_preexec(cpu_limit: int = 10, mem_mb: int = 512, fsize_mb: int = 10):
    def _apply():
        os.setsid()
        try:
            libc = ctypes.CDLL("libc.so.6", use_errno=True)
            # PR_SET_NO_NEW_PRIVS = 38
            libc.prctl(38, 1, 0, 0, 0)
        except Exception:
            pass
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_limit, cpu_limit))
        resource.setrlimit(resource.RLIMIT_FSIZE, (fsize_mb * 1024 * 1024, fsize_mb * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_NOFILE, (128, 128))
        try:
            resource.setrlimit(resource.RLIMIT_AS, (mem_mb * 1024 * 1024, mem_mb * 1024 * 1024))
        except Exception:
            pass
    return _apply


def _real_preexec():
    os.setsid()
    resource.setrlimit(resource.RLIMIT_CPU, (30, 30))
    resource.setrlimit(resource.RLIMIT_FSIZE, (50 * 1024 * 1024, 50 * 1024 * 1024))


def action(op, p):
    if op == "inactiveFiles":
        return inactive_files(scripts=p.get("scripts") is True, include_recent=p.get("includeRecent") is True)
    if op in readonly:
        return query(op, p)
    if op == "metrics":
        return metrics()
    if op == "version":
        return check_version(p["node"])
    if op == "observe":
        if scanlock.acquire(False):
            try:
                observe()
            finally:
                scanlock.release()
        return True
    if op == "live":
        return live()
    if op == "files":
        return files(p["path"], int(p.get("offset", 0)))
    if op == "scan":
        return startscan()
    if op == "cancel":
        cancel.set()
        return True
    if op == "status":
        return job
    if op == "backup":
        return backup()
    if op == "restore":
        if job.get("busy"):
            raise ValueError("Espera a que termine el inventario")
        backup()
        with connect() as c:
            c.execute("begin immediate")
            return restore(c, p)
    if op == "relatedFiles":
        r = None
        with connect() as c:
            r = row(c, p["node"])
        n = node(r)
        if n["source"] != "dpkg" or not re.fullmatch(
            r"[a-z0-9][a-z0-9+.:-]*", n["name"]
        ):
            raise ValueError("Paquete no válido")
        return run("dpkg-query", "-L", n["name"]).splitlines()[:500]
    if op == "termSandboxReset":
        sb = _term_sandbox_root()
        shutil.rmtree(sb, ignore_errors=True)
        sb = _term_sandbox_root()
        return {"cwd": str(sb), "home": str(sb), "mode": "sandbox"}
    if op == "termContext":
        mode = p.get("mode") if p.get("mode") in ("real", "edu", "sandbox") else "real"
        if mode in ("edu", "sandbox"):
            sb = _term_sandbox_root()
            raw_cwd = p.get("cwd") or str(sb)
            cwd_p = Path(raw_cwd).expanduser()
            if not cwd_p.is_dir() or not _inside_sandbox(cwd_p, sb):
                raw_cwd = str(sb)
            return term_context(raw_cwd, str(sb))
        raw_cwd = p.get("cwd") or str(ROOT)
        return term_context(raw_cwd, str(p.get("prevCwd") or ""))
    if op == "termComplete":
        mode = p.get("mode") if p.get("mode") in ("real", "edu", "sandbox") else "real"
        text = str(p.get("text", ""))
        if mode in ("edu", "sandbox"):
            sb = _term_sandbox_root()
            cwd_p = Path(p.get("cwd") or str(sb)).expanduser()
            cwd = str(cwd_p if cwd_p.is_dir() and _inside_sandbox(cwd_p, sb) else sb)
        else:
            raw_cwd = p.get("cwd") or str(ROOT)
            cwd = str(Path(raw_cwd).expanduser())
            if not Path(cwd).is_dir():
                cwd = str(ROOT)
        head, _, token = text.rpartition(" ")
        is_cmd = not head.strip() and "/" not in token
        dirs_only = head.strip().split(" ", 1)[0] == "cd" if head.strip() else False
        cands = term_candidates(token, cwd, dirs_only=dirs_only, commands=is_cmd)
        matches = [c for c in cands if c.lower().startswith(token.lower())][:30]
        return {"head": head + (" " if head or text.endswith(" ") else ""), "token": token, "matches": matches}
    if op == "termExec":
        cmd = p.get("cmd", "")
        if not isinstance(cmd, str) or not cmd.strip() or len(cmd) > 4000:
            raise ValueError("Comando no válido")
        mode = p.get("mode") if p.get("mode") in ("real", "edu", "sandbox") else "real"
        isolated = mode in ("edu", "sandbox")
        if isolated:
            sb = _term_sandbox_root()
            _purge_sandbox_links(sb)
            raw_cwd = p.get("cwd") or str(sb)
            cwd_p = Path(raw_cwd).expanduser()
            cwd = str(cwd_p.resolve() if cwd_p.is_dir() and _inside_sandbox(cwd_p, sb) else sb)
            blocked_msg = _validate_sandbox_command(cmd, Path(cwd), sb)
            if blocked_msg:
                return {
                    "out": "",
                    "err": blocked_msg,
                    "code": 126,
                    "cwd": cwd,
                    "mode": mode,
                    "isolated": True,
                    "user": "practica",
                    "host": "sandbox-rsm",
                    "home": str(sb),
                    "added": [],
                    "removed": [],
                    "suggestions": [],
                }
        else:
            raw_cwd = p.get("cwd") or str(ROOT)
            cwd = str(Path(raw_cwd).expanduser())
            if not Path(cwd).is_dir():
                cwd = str(ROOT)
            if not p.get("confirm_destructive"):
                for pat, reason in _DESTRUCTIVE_PATTERNS:
                    if pat.search(cmd):
                        return {
                            "needs_confirm": True,
                            "warning": "Operación potencialmente destructiva detectada en la terminal real.",
                            "explanation": reason,
                            "out": "",
                            "err": "",
                            "code": 0,
                            "cwd": cwd,
                            "mode": mode,
                            "isolated": False,
                            "user": os.getenv("USER") or Path.home().name,
                            "host": os.uname().nodename,
                            "home": str(HOME),
                        }

        before_snap = dir_snapshot(cwd)
        marker = "__RSM_CWD__:"
        script = f'{cmd}\n__r=$?\nprintf "\\n{marker}%s\\n" "$PWD"\nexit $__r'
        timeout_s = 10 if isolated else 30
        max_out = 65536 if isolated else 200000
        env = (
            {
                "PATH": "/usr/local/bin:/usr/bin:/bin",
                "HOME": str(sb),
                "TMPDIR": str(sb / "tmp"),
                "TERM": "xterm-256color",
                "LANG": os.getenv("LANG", "C.UTF-8"),
                "RSM_SANDBOX": "1",
            }
            if isolated
            else None
        )
        proc = None
        global _BWRAP_OK
        if isolated and _BWRAP_OK is None:
            _BWRAP_OK = _check_bwrap_available()
        if isolated and not _BWRAP_OK:
            return {
                "out": "",
                "err": "Aislamiento real (Bubblewrap) no disponible en este entorno; la ejecución en Sandbox está deshabilitada por seguridad (fallo seguro).",
                "code": 126,
                "cwd": cwd,
                "mode": mode,
                "isolated": True,
                "isolated_os": False,
                "sandbox_disabled": True,
                "sandbox_kind": "deshabilitado_sin_bwrap",
                "user": "practica",
                "host": "sandbox-rsm",
                "home": str(sb),
                "added": [],
                "removed": [],
                "suggestions": [],
            }
        use_bwrap = bool(isolated and _BWRAP_OK)
        exec_argv = (
            [
                "bwrap",
                "--ro-bind", "/usr", "/usr",
                "--ro-bind", "/bin", "/bin",
                "--ro-bind", "/lib", "/lib",
                *(["--ro-bind", "/lib64", "/lib64"] if Path("/lib64").exists() else []),
                *(["--ro-bind", "/etc/alternatives", "/etc/alternatives"] if Path("/etc/alternatives").exists() else []),
                *(["--ro-bind", "/etc/ld.so.cache", "/etc/ld.so.cache"] if Path("/etc/ld.so.cache").exists() else []),
                "--dev", "/dev",
                "--proc", "/proc",
                "--bind", str(sb), str(sb),
                "--tmpfs", "/tmp",
                "--unshare-net",
                "--die-with-parent",
                "/bin/bash", "-c", script,
            ]
            if use_bwrap
            else ["/bin/bash", "-c", script]
        )
        try:
            proc = subprocess.Popen(
                exec_argv,
                cwd=cwd,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                preexec_fn=_sandbox_preexec() if isolated else _real_preexec,
            )
            out, err = proc.communicate(timeout=timeout_s)
            out = out or ""
            err = err or ""
            new_cwd = cwd
            idx = out.rfind("\n" + marker)
            if idx != -1:
                tail = out[idx + 1 + len(marker) :].splitlines()[0].strip()
                out = out[:idx]
                if tail and Path(tail).is_dir():
                    if not isolated or _inside_sandbox(Path(tail), sb):
                        new_cwd = str(Path(tail).resolve())
            after_snap = dir_snapshot(new_cwd if new_cwd == cwd else cwd)
            added = sorted(k + ("/" if after_snap[k] == "dir" else "") for k in after_snap if k not in before_snap)
            removed = sorted(k + ("/" if before_snap[k] == "dir" else "") for k in before_snap if k not in after_snap)
            if isolated:
                _purge_sandbox_links(sb)
            return {
                "out": out[:max_out],
                "err": err[:max_out],
                "code": proc.returncode,
                "cwd": new_cwd,
                "mode": mode,
                "isolated": isolated,
                "isolated_os": use_bwrap,
                "sandbox_kind": "bwrap" if use_bwrap else ("simulador_restringido" if isolated else "real"),
                "user": "practica" if isolated else (os.getenv("USER") or Path.home().name),
                "host": "sandbox-rsm" if isolated else os.uname().nodename,
                "home": str(sb) if isolated else str(HOME),
                "added": added[:20],
                "removed": removed[:20],
                "suggestions": term_suggest(cmd, new_cwd, proc.returncode) if proc.returncode else [],
            }
        except subprocess.TimeoutExpired:
            if proc is not None:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except Exception:
                    proc.kill()
                proc.communicate()
            return {
                "out": "",
                "err": f"Tiempo de espera agotado ({timeout_s} s).",
                "code": 124,
                "cwd": cwd,
                "mode": mode,
                "isolated": isolated,
                "user": "practica" if isolated else (os.getenv("USER") or Path.home().name),
                "host": "sandbox-rsm" if isolated else os.uname().nodename,
                "home": str(sb) if isolated else str(HOME),
            }
    if op == "folder":
        path = safe(p["path"])
        if not path.is_dir():
            raise ValueError("No es carpeta")
        subprocess.Popen(["gio", "open", path.as_uri()])
        return True
    with connect() as c:
        if op == "ackInventory":
            # Solo los avisos vistos por este cliente, sin afectar cambios concurrentes.
            c.executemany(
                "update records set body=json_set(body,'$.seenAt',datetime('now')) "
                "where id=? and kind='Inventario' and json_extract(body,'$.section') is not null "
                "and json_extract(body,'$.seenAt') is null",
                [(key,) for key in p["ids"]],
            )
            return True
        if op == "projectGuide":
            from rsm_core.tracking import project_guide
            c.execute("begin")
            return project_guide(c, p["node"])
        if op == "incidentsScan":
            return scan_incidents(c)
        if op == "devicesScan":
            return scan_live_devices(c)
        if op == "incidentReverify":
            return reverify_incident(c, p["id"])
        if op == "incidentReviewed":
            return mark_reviewed(c, p["id"])
        if op == "incidentUpdate":
            return update_incident_state(c, p["id"], p["state"], p.get("note", ""))
        if op == "incidentSolve":
            return register_solution(c, p["id"], p)
        if op == "incidentAck":
            ids = p.get("ids") or []
            if ids:
                c.executemany(
                    "UPDATE incidents SET read_at=COALESCE(read_at, datetime('now')) WHERE id=?",
                    [(i,) for i in ids],
                )
            else:
                c.execute("UPDATE incidents SET read_at=COALESCE(read_at, datetime('now'))")
            return True
        if op == "incidentLink":
            c.execute(
                "UPDATE incidents SET component_id=?, project_id=?, association_role=?, association_confidence='Manual' WHERE id=?",
                (p.get("component_id"), p.get("project_id") or p.get("component_id"), p.get("role", "Proyecto afectado"), p["id"]),
            )
            if p.get("component_id"):
                c.execute(
                    "INSERT OR REPLACE INTO incident_component_links(incident_id, node_id, role, confidence, manual) VALUES(?,?,?,?,1)",
                    (p["id"], p["component_id"], p.get("role", "Proyecto afectado"), "Manual"),
                )
            return incident_detail(c, p["id"])
        if op == "incidentConfigSave":
            return save_incident_config(c, p)
        if op == "incidentCreate":
            import hashlib as _hl
            title = str(p.get("title") or "").strip()
            if not title:
                raise ValueError("El título del error es obligatorio")
            sev = str(p.get("severity") or "Medio")
            if sev not in SEVERITIES:
                sev = "Medio"
            app_name = str(p.get("app_name") or "Manual").strip()
            comp_id = p.get("component_id") or None
            if comp_id and not row(c, comp_id):
                raise ValueError("Componente asociado inexistente")
            hdesc = str(p.get("human_desc") or title).strip()
            ts = now()
            boot_id = get_current_boot_id()
            life_state = "Resuelto" if p.get("solution") else "Activo"
            fp = _hl.sha1(f"manual:{app_name}:{title}:{ts}".encode()).hexdigest()[:24]
            inc_id = uid()
            diag = build_human_diagnosis(
                title[:180], "Manual", sev, life_state,
                {"app_name": app_name[:80], "confidence": "Manual" if comp_id else "Media"},
                {}, 1, None, app_name[:80],
            )
            c.execute(
                """INSERT INTO incidents(
                    id, fingerprint, source_name, title, severity, origin, state, lifecycle_state,
                    boot_id, app_name, project_id, component_id, process_name, error_type,
                    human_desc, evidence, diagnosis_json, confidence, association_confidence,
                    occurrences_count, first_seen, last_seen, detected_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?,?)""",
                (
                    inc_id, fp, "manual", title[:180], sev, str(p.get("origin") or "Aplicaciones")[:60],
                    "Solucionado" if p.get("solution") else "Nuevo", life_state,
                    boot_id, app_name[:80], comp_id, comp_id, app_name[:80], "Manual",
                    hdesc[:500], str(p.get("evidence") or hdesc)[:1000], dump(diag),
                    "Manual", "Manual" if comp_id else "Media", ts, ts, ts,
                ),
            )
            c.execute(
                "INSERT INTO incident_occurrences(id, incident_id, occurred_at, detected_at, source_name, executable, evidence, boot_id) VALUES(?,?,?,?,?,?,?,?)",
                (uid(), inc_id, ts, ts, "manual", app_name[:80], hdesc[:400], boot_id),
            )
            c.execute(
                "INSERT INTO incident_actions(id, incident_id, time, action_type, detail, actor) VALUES(?,?,?,?,?,?)",
                (uid(), inc_id, ts, "Creación manual", title[:160], "Usuario"),
            )
            if p.get("solution"):
                register_solution(c, inc_id, {
                    "diagnosis": hdesc[:240],
                    "real_cause": str(p.get("cause") or "Registrada manualmente").strip(),
                    "procedure": str(p.get("solution")).strip(),
                    "verified": 1,
                })
            return incident_detail(c, inc_id)
        if op == "incidentEdit":
            inc_id = p["id"]
            cur = c.execute("SELECT * FROM incidents WHERE id=?", (inc_id,)).fetchone()
            if not cur:
                raise ValueError("Incidente no encontrado")
            title = str(p.get("title") if p.get("title") is not None else cur["title"]).strip()
            if not title:
                raise ValueError("El título no puede quedar vacío")
            sev = str(p.get("severity") or cur["severity"])
            if sev not in SEVERITIES:
                raise ValueError("Severidad no válida")
            origin = str(p.get("origin") or cur["origin"] or "Otros")[:60]
            hdesc = str(p.get("human_desc") if p.get("human_desc") is not None else (cur["human_desc"] or "")).strip()
            comp_id = p.get("component_id") if "component_id" in p else cur["component_id"]
            if comp_id and not row(c, comp_id):
                raise ValueError("Componente asociado inexistente")
            c.execute(
                "UPDATE incidents SET title=?, severity=?, origin=?, human_desc=?, component_id=? WHERE id=?",
                (title[:180], sev, origin, hdesc[:500], comp_id, inc_id),
            )
            c.execute(
                "INSERT INTO incident_actions(id, incident_id, time, action_type, detail, actor) VALUES(?,?,?,?,?,?)",
                (uid(), inc_id, now(), "Edición", f"Actualizado ({sev} · {origin})", "Usuario"),
            )
            return incident_detail(c, inc_id)
        if op == "incidentDelete":
            inc_id = p["id"]
            cur = c.execute("SELECT source_name, state FROM incidents WHERE id=?", (inc_id,)).fetchone()
            if not cur:
                raise ValueError("Incidente no encontrado")
            if cur["source_name"] != "manual" and cur["state"] != "Ignorado":
                raise ValueError("Solo se permite eliminar incidentes manuales o ignorados para preservar el historial")
            c.execute("DELETE FROM incidents WHERE id=?", (inc_id,))
            return True
        if op == "unusedImpact":
            from rsm_core.risk import evaluate_component
            return evaluate_component(c, p["node"], run_simulation=bool(p.get("simulate")))
        if op == "protectComponent":
            from rsm_core.risk import set_protected
            return set_protected(c, p["node"], bool(p.get("protected", True)))
        if op == "markUsed":
            nid = p["node"]
            r = row(c, nid)
            manual = json.loads(r["manual"])
            manual["recent"] = "Uso reciente"
            c.execute("UPDATE nodes SET manual=? WHERE id=?", (dump(manual), nid))
            old_u = c.execute("SELECT n, seconds FROM usage WHERE node=?", (nid,)).fetchone()
            c.execute(
                "INSERT OR REPLACE INTO usage(node, last, n, seconds, active) VALUES(?,?,?,?,0)",
                (nid, time.time(), (old_u["n"] if old_u else 0) + 1, old_u["seconds"] if old_u else 0),
            )
            record(c, nid, "Seguimiento", f"Uso confirmado · {r['name']}", "Marcado manualmente como usado recientemente", origin="Manual")
            return True
        if op == "projectProgress":
            import subprocess as _sp
            target_id = p.get("node")
            auto_apply = bool(p.get("auto_apply"))
            rows = [row(c, target_id)] if target_id else c.execute(
                "SELECT * FROM nodes WHERE kind='Proyecto'"
            ).fetchall()
            results = []
            for r in rows:
                n = node(r)
                proj_path = n.get("path") or n.get("folder") or ""
                if proj_path.startswith("~/"):
                    proj_path = str(Path.home() / proj_path[2:])
                commits = []
                recent_files = []
                if proj_path and Path(proj_path).is_dir():
                    if (Path(proj_path) / ".git").exists():
                        try:
                            out = _sp.run(
                                ["git", "-C", proj_path, "log", "-n", "8", "--pretty=format:%s"],
                                capture_output=True, text=True, timeout=3,
                            )
                            if out.returncode == 0:
                                commits = [ln.strip() for ln in out.stdout.splitlines() if ln.strip()]
                        except Exception:
                            pass
                    try:
                        entries = []
                        for f in Path(proj_path).iterdir():
                            if f.name.startswith("."):
                                continue
                            entries.append((f.stat().st_mtime, f.name))
                        entries.sort(reverse=True)
                        recent_files = [name for _, name in entries[:6]]
                    except Exception:
                        pass
                pending_tasks = records(
                    c,
                    "kind='Tarea' and (node=? or json_extract(body,'$.project')=?) and json_extract(body,'$.state')!='Completada' and json_extract(body,'$.state')!='Cancelada'",
                    (n["id"], n["id"]),
                    limit=50,
                )
                matched = []
                blob = " ".join(commits + recent_files).lower()
                for tk in pending_tasks:
                    words = [w for w in str(tk.get("title") or "").lower().split() if len(w) >= 5]
                    if words and any(w in blob for w in words):
                        matched.append(tk["id"])
                        if auto_apply:
                            tk["state"] = "Completada"
                            task(c, {**tk, "id": tk["id"], "node": tk.get("node") or n["id"], "origin": "IA"})
                if auto_apply and (commits or recent_files):
                    record(
                        c, n["id"], "Avance",
                        f"Revisión de avances · {n['name']}",
                        f"Commits: {', '.join(commits[:3]) or 'N/D'} · Archivos recientes: {', '.join(recent_files[:4]) or 'N/D'}",
                        origin="IA",
                    )
                results.append({
                    "id": n["id"],
                    "name": n["name"],
                    "path": proj_path,
                    "commits": commits[:5],
                    "recent_files": recent_files[:5],
                    "pending_count": len(pending_tasks),
                    "matched_task_ids": matched,
                    "applied": auto_apply,
                })
            return {"projects": results}
        if op == "state":
            return state(c)
        if op == "export":
            return export(c)
        if op == "saveReport":
            return report(c, p["period"], p.get("end"), True)
        if op == "launch":
            r = row(c, p["node"])
            path = safe(json.loads(r["auto"])["launcher"])
            if (
                path.parent
                not in (
                    Path("/usr/share/applications"),
                    HOME / ".local/share/applications",
                    Path("/usr/local/share/applications"),
                )
                or path.suffix != ".desktop"
            ):
                raise ValueError("Lanzador excluido")
            subprocess.Popen(["gio", "launch", str(path)])
            record(c, r["id"], "Acción", "Apertura solicitada", r["name"])
            return True
        return update(c, op, p)


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(20)

    def log_message(self, *a):
        pass

    def send(self, b, status=200, mime="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; style-src 'self' 'unsafe-inline'",
        )
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.headers.get("Host") != HOST:
            return self.send(b"{}", 403)
        path = self.path.split("?")[0]
        if path.startswith("/api/risk"):
            token = self.headers.get("X-Map", "")
            if not (secrets.compare_digest(token, TOKEN) or secrets.compare_digest(token, READ)):
                return self.send(b"{}", 403)
            from rsm_core.risk import get_risk_assessment, list_risk_assessments
            with connect() as c:
                if path == "/api/risk":
                    return self.send(dump(list_risk_assessments(c)).encode())
                nid = path.removeprefix("/api/risk/").strip("/")
                if nid:
                    d = get_risk_assessment(c, nid)
                    return self.send(dump(d or {}).encode(), 200 if d else 404)
            return self.send(b"{}", 404)
        if path.startswith("/api/incidents"):
            token = self.headers.get("X-Map", "")
            if not (secrets.compare_digest(token, TOKEN) or secrets.compare_digest(token, READ)):
                return self.send(b"{}", 403)
            from urllib.parse import parse_qs, urlparse
            qs = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items() if v}
            with connect() as c:
                if path == "/api/incidents/summary":
                    return self.send(dump(incident_summary(c)).encode())
                if path == "/api/incidents/recent":
                    return self.send(dump(list_incidents(c, {**qs})[:25]).encode())
                if path == "/api/incidents/critical":
                    return self.send(dump(list_incidents(c, {**qs, "severity": "Crítico"})).encode())
                if path == "/api/incidents":
                    return self.send(dump(list_incidents(c, qs)).encode())
                parts = path.removeprefix("/api/incidents/").split("/")
                if len(parts) == 1 and parts[0]:
                    return self.send(dump(incident_detail(c, parts[0])).encode())
                if len(parts) == 2 and parts[1] == "history":
                    d = incident_detail(c, parts[0])
                    return self.send(dump({"id": d["id"], "occurrences": d["occurrences"], "actions": d["actions"], "solutions": d["solutions"]}).encode())
            return self.send(b"{}", 404)
        if path == "/":
            path = "/index.html"
        rel = path.lstrip("/")
        if ".." in rel or rel not in (
            "index.html",
            "icon.svg",
            "styles/tokens.css",
            "styles/layout.css",
            "styles/components.css",
            "styles/diagrams.css",
            "styles/panels.css",
            "vendor/lucide.min.js",
            "js/core.js",
            "js/chat.js",
            "js/assistant.js",
            "js/term.js",
            "js/errors.js",
            "js/diagrams.js",
            "js/views.js",
            "js/maintenance.js",
            "js/inspector.js",
            "js/forms.js",
        ):
            return self.send(b"{}", 404)
        self.send(
            (ROOT / "v2" / rel).read_bytes(), mime=mimetypes.guess_type(path)[0]
        )

    def do_POST(self):
        op = self.path.removeprefix("/api/")
        token = self.headers.get("X-Map", "")
        if (
            op == "login"
            and self.headers.get("Host") == HOST
            and self.headers.get("Origin") == "http://" + HOST
            and tickets.pop(token, 0) > time.monotonic()
        ):
            return self.send(dump({"access": TOKEN}).encode())
        if (
            self.headers.get("Host") != HOST
            or self.headers.get("Origin") not in (None, "http://" + HOST)
            or not (
                secrets.compare_digest(token, TOKEN)
                or op in readonly
                and secrets.compare_digest(token, READ)
            )
        ):
            return self.send(b"{}", 403)
        try:
            length = int(self.headers["Content-Length"])
            if not 0 <= length <= 32 * 2**20:
                raise ValueError("Tamaño no válido")
            payload = json.loads(self.rfile.read(length))
            if op == "aiModels":
                res = chat.models()
            elif op == "aiKeyStatus":
                res = chat.key_status()
            elif op == "aiKeySave":
                res = chat.save_key(payload.get("provider", ""), payload.get("key", ""))
            elif op == "aiChat":
                from rsm_core.rce.privacy_engine import sanitize_text
                from rsm_core.rce.provider_adapter import adapt_for_provider
                prov_name = str(payload.get("provider") or "ollama")
                prov_cfg = adapt_for_provider(prov_name)
                if prov_cfg["is_external"] and os.environ.get("RSM_ALLOW_EXTERNAL_AI") != "1":
                    raise ValueError("Proveedores externos deshabilitados temporalmente en la beta pública por privacidad. Usa Ollama local o define RSM_ALLOW_EXTERNAL_AI=1.")
                redact_flag = bool(prov_cfg["default_redact"] or payload.get("redact"))
                safe_msgs = [
                    {
                        "role": str(m.get("role") or "user"),
                        "content": sanitize_text(m.get("content", ""), redact_sensitive=redact_flag),
                    }
                    for m in (payload.get("messages") or [])
                    if isinstance(m, dict)
                ]
                res = chat.reply({**payload, "messages": safe_msgs})
            else:
                res = action(op, payload)
            self.send(dump(res).encode())
        except Exception as e:
            self.send(
                dump(
                    {
                        "error": str(e)[:180]
                        if isinstance(e, (ValueError, OSError))
                        else type(e).__name__
                    }
                ).encode(),
                400,
            )


def serve(headless=False):
    import fcntl
    import socket

    lock = open(BASE / "run.lock", "w")
    sock = Path(os.environ.get("XDG_RUNTIME_DIR", BASE)) / "russel-map.sock"
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        with socket.socket(socket.AF_UNIX) as client:
            client.connect(str(sock))
            client.sendall(b"open")
        return
    init()
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)

    def issue():
        ticket = secrets.token_urlsafe(32)
        for k, v in list(tickets.items()):
            if v < time.monotonic():
                tickets.pop(k, None)
        tickets[ticket] = time.monotonic() + 60
        return ticket

    def launch():
        webbrowser.open("http://" + HOST + "/#open-" + issue())

    def local():
        if sock.exists() and sock.is_socket():
            sock.unlink()
        with socket.socket(socket.AF_UNIX) as s:
            s.bind(str(sock))
            s.listen(4)
            while True:
                conn, _ = s.accept()
                with conn:
                    conn.settimeout(2)
                    try:
                        cmd = conn.recv(16)
                        if cmd == b"open":
                            launch()
                        if cmd == b"ticket":
                            conn.sendall(issue().encode("ascii"))
                        if cmd == b"read":
                            conn.sendall(READ.encode())
                    except OSError:
                        pass

    threading.Thread(target=local, daemon=True).start()
    start_background_monitor()
    if not headless:
        launch()
    server.serve_forever()
