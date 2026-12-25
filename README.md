# Russel System Management (RSM)

**Intelligent Linux System Management, Diagnostics and AI Context Engineering.**

> 🌐 [Leer en Español (README.es.md)](README.es.md) · Recommended GitHub repository: `russel-system-management` · Version: `v3.0.0-beta.1`

*(Formerly known as **Russel System Map**.)*

## Overview

**Russel System Management (RSM)** is a local-first Linux desktop and web platform for system administration, diagnostics, conservative uninstall-risk evaluation, and **AI Context Engineering** powered by **Russel Context Engine 2.0 (RCE)** and **Component Intelligence Engine (CIE)**.

## Key Features

- **Interactive System Map & Explorer**: hierarchical, relational, and explorer views with editable layouts persisted in SQLite.
- **Russel Context Engine 2.0 (RCE) (`rsm_core/rce/`)**:
  - Metadata-driven semantic classifier and multi-label intent engine.
  - Read-only domain collectors (CPU, multi-GPU VRAM, RAM, storage, AI models/params/quantization, networks, security, apps, systemd services, Docker, projects, incidents).
  - Standardized evidence provenance, freshness, and contradiction checks.
  - Recursive `privacy_engine.py` redacting credentials, private keys, IPv4/IPv6 (including compressed), user paths, and framing system logs as untrusted data.
- **Component Intelligence Engine (CIE) (`rsm_core/rce/component_intelligence/`)**:
  - Top **Detected Relevance** block backed by verified findings (hidden when no real findings exist).
  - 30+ specialized profiles and safe read-only file analyzers (`O_NOFOLLOW` + `fstat()`, Python AST, JS/TS, Shell, SQLite with active-WAL protection, configs, docs, logs, `.deb`/ELF, directories).
- **Conservative Uninstall Risk Engine**: distinguishes failed dependency queries from zero reverse-deps, validates APT simulation targets, and invalidates cache on `dpkg` status or graph changes.
- **Fail-Closed Terminal Sandbox**: Bubblewrap isolation for sandbox/educational modes (disables execution if `bwrap` userns is unavailable), plus destructive-command confirmation in real mode.

## Installation & Running from Source (Backend + Frontend + SQLite)

> **For humans & AI coding assistants:** RSM does **not** require Node.js, Docker, Nginx, or an external database server at runtime. A single Python process serves both the HTTP API and the static `v2/` frontend, and automatically initializes SQLite on first launch.

### 1. System Architecture at Runtime

- **Backend + Frontend Server (`abrir.py` → `rsm_core/api.py`)**: Binds exclusively to `127.0.0.1:18763`, serves the JSON API and the modular static frontend (`v2/index.html`, `v2/js/`, `v2/styles/`), and enforces CSP, `Host`, `Origin`, and one-time session tickets.
- **SQLite Database (`rsm_core/store.py`)**: Automatically creates and migrates `~/.local/share/russel-system-map/map.sqlite3` (WAL mode + FTS5) on first run. No manual SQL setup is required.
- **Desktop Launcher (`launch.py`)**: Connects to the user `systemd` service (`russel-map-web.service` via `$XDG_RUNTIME_DIR/russel-map.sock`), requests a one-time auth ticket, and opens either the native GTK/WebKit2 window (`./launch.py`) or your default browser (`./launch.py --browser`).

### 2. Install Dependencies

*(Tested on Ubuntu 26.04.1; other Ubuntu versions or distributions require testing on the target system.)*

```bash
sudo apt update
sudo apt install -y python3 python3-psutil systemd xdg-utils \
  python3-gi gir1.2-gtk-3.0 gir1.2-webkit2-4.1 \
  bubblewrap pciutils usbutils
```

- `python3-gi`, `gir1.2-gtk-3.0`, `gir1.2-webkit2-4.1` are required only for the native GTK/WebKit2 desktop window (`./launch.py`).
- `bubblewrap` enables fail-closed isolation in the Educational/Sandbox terminal mode.

### 3. Run from Source

#### Option A — Direct run (simplest for development & AI IDEs)
Starts the backend, frontend (`v2/`), and SQLite database directly in your terminal without configuring `systemd`:

```bash
python3 ./abrir.py
```

#### Option B — Desktop / `systemd` user service mode
Configure the user service pointing to your cloned directory (replace `/path/to/russel-system-management` with your actual repository path):

```bash
mkdir -p ~/.config/systemd/user
sed "s|%h/Russel-System-Map|/path/to/russel-system-management|g" deployment/russel-map-web.service > ~/.config/systemd/user/russel-map-web.service
systemctl --user daemon-reload
systemctl --user enable --now russel-map-web.service
```

Then launch the app:

```bash
./launch.py           # Native GTK / WebKit2 window
./launch.py --browser # Local browser tab (127.0.0.1:18763)
```

### 4. Verify Installation & Run Tests

```bash
./rsm check                                           # Verify SQLite integrity & foreign keys
python3 -m compileall -q rsm_core launch.py abrir.py  # Verify Python syntax
python3 -m unittest discover -s tests -p "test_*.py" -v  # Run isolated unit test suite
```

## Documentation

- [Español (README.es.md)](README.es.md)
- [Architecture](ARCHITECTURE.md)
- [Russel Context Engine 2.0](RCE.md)
- [Component Intelligence Engine](CIE.md)
- [Security Policy](SECURITY.md)
- [Contributing](CONTRIBUTING.md)
- [Changelog](CHANGELOG.md)

## Public Beta Status & Known Limitations

- **Status (`v3.0.0-beta.1`)**: Experimental beta. Not certified vulnerability-free.
- **External AI Providers**: Disabled by default in the backend for privacy (`RSM_ALLOW_EXTERNAL_AI=1` to opt in). Local Ollama works out of the box.
- **Terminal Sandbox**: Fail-closed when Bubblewrap user namespaces are unavailable.
- **File Inspection**: Level 1 (`metadata_only`) by default (`RSM_ALLOW_PROJECT_INSPECT=1` for authorized structural analysis).
- **Multi-GPU**: Per-PCI metric separation across multiple GPUs has known limitations under active development.

## Third-Party Licenses & Project License

- **Lucide Icons** (`v2/vendor/lucide.min.js`): ISC License — see [v2/LICENSE](v2/LICENSE).
- **Project License**: GNU General Public License v3.0 (GPL-3.0) — see [LICENSE](LICENSE).
