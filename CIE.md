# Component Intelligence Engine (CIE)

CIE es la capa de inteligencia de componentes sobre **RCE 2.0** en **Russel System Management (RSM)** (`rsm_core/rce/component_intelligence/` + `rsm_core/rce/collectors/files/`).

## Capacidades

- **Bloque superior (`relevance` + hasta 4 `findings`)**: muestra únicamente hallazgos reales y verificables del componente o archivo seleccionado (ocultándose si no existen evidencias).
- **Registro extensible de perfiles (`profile_registry.py`)**: perfiles diferenciados para CPU, GPU, RAM, Placa madre, NVMe/SSD/HDD/USB, Sistema operativo, Modelos LLM/Programación, Proveedores externos, Ethernet/Wi-Fi, Firewall/Seguridad, Navegadores/Editores/Aplicaciones, Servicios systemd, Docker, Proyectos y 9 tipos de archivo/directorio.
- **Analizadores seguros de archivos (`collectors/files/`)**: Python (AST), JS/TS, HTML/CSS, Shell (comandos sensibles sin ejecución), SQLite (`sqlite_master` + bloqueo si hay WAL activo), JSON/YAML/CONF/INI/`.service`, Markdown/TXT/PDF, Logs/`.crash`, `.deb`/ELF y directorios no recursivos, todos protegidos con `O_NOFOLLOW`, `fstat()`, bloqueo de symlinks/hardlinks y exclusión de `.ssh`/`.gnupg`/`.env`/cookies.
