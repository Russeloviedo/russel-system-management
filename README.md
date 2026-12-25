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

## Quick Start

```bash
./launch.py           # Native GTK / WebKit2 window
./launch.py --browser # Local browser tab (127.0.0.1:18763)
./rsm check           # Verify SQLite integrity and foreign keys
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
