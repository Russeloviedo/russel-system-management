# Russel System Management (RSM)

**Administración inteligente de sistemas Linux, diagnóstico e ingeniería de contexto para inteligencia artificial.**

> 🌐 [Read in English (README.md)](README.md) · Repositorio recomendado en GitHub: `russel-system-management` · Versión: `v3.0.0-beta.1`

*(Anteriormente denominado **Russel System Map**.)*

## Descripción general

**Russel System Management (RSM)** es una plataforma local de escritorio y web para Linux orientada a la administración del sistema, diagnóstico de incidentes, evaluación conservadora de riesgo de desinstalación e **ingeniería de contexto para inteligencia artificial** mediante **Russel Context Engine 2.0 (RCE)** y **Component Intelligence Engine (CIE)**.

## Características principales

- **Mapa interactivo y Explorador**: vistas jerárquica, relacional y explorador con diagramas editables persistidos en SQLite.
- **Russel Context Engine 2.0 (RCE) (`rsm_core/rce/`)**:
  - Clasificador semántico basado en metadatos e interpretación multi-intención.
  - Recolectores especializados en solo lectura (CPU, multi-GPU VRAM, RAM, almacenamiento, modelos IA/parámetros/cuantización, redes, seguridad, aplicaciones, servicios systemd, Docker, proyectos e incidentes).
  - Validación estandarizada de evidencias, procedencia, vigencia y contradicciones.
  - Motor de privacidad (`privacy_engine.py`) con redacción recursiva de credenciales, IPv4/IPv6 comprimidas, rutas personales y protección anti-inyección.
- **Component Intelligence Engine (CIE)**:
  - Bloque superior de **Relevancia detectada** sustentado únicamente en hallazgos reales y verificables.
  - Más de 30 perfiles especializados y analizadores seguros de archivos (`O_NOFOLLOW` + `fstat()`, Python AST, JS/TS, Shell, SQLite con protección WAL, configuraciones, documentos, logs, `.deb`/ELF y directorios).
- **Motor conservador de riesgo de desinstalación**: distingue fallos de consulta de ausencia de dependientes, valida simulaciones `apt-get --simulate remove` e invalida caché ante cambios en `dpkg` o relaciones.
- **Terminal con fallo seguro (fail-closed)**: aislamiento con Bubblewrap en modo Sandbox/Educativo (deshabilitado si `bwrap` no está disponible) y confirmación en modo real.

## Instalación y Ejecución desde Código Fuente (Backend + Frontend + SQLite)

> **Para humanos e IAs en IDEs:** RSM **no** requiere Node.js, Docker, Nginx ni un servidor de base de datos externo en tiempo de ejecución. Un solo proceso Python sirve tanto la API HTTP como el frontend estático `v2/`, e inicializa SQLite automáticamente en el primer arranque.

### 1. Cómo se ensambla en ejecución

- **Servidor Backend + Frontend (`abrir.py` → `rsm_core/api.py`)**: Escucha exclusivamente en `127.0.0.1:18763`, sirve la API JSON y el frontend modular (`v2/index.html`, `v2/js/`, `v2/styles/`), y aplica CSP, validación de `Host`/`Origin` y tickets de sesión de un solo uso.
- **Base de datos SQLite (`rsm_core/store.py`)**: Crea y migra automáticamente `~/.local/share/russel-system-map/map.sqlite3` (modo WAL + FTS5) al iniciar por primera vez. No requiere ejecutar scripts SQL manuales.
- **Lanzador de escritorio (`launch.py`)**: Se conecta al servicio `systemd` de usuario (`russel-map-web.service` mediante `$XDG_RUNTIME_DIR/russel-map.sock`), solicita un ticket de un solo uso y abre la ventana nativa GTK/WebKit2 (`./launch.py`) o el navegador predeterminado (`./launch.py --browser`).

### 2. Instalar dependencias del sistema

*(Probado en Ubuntu 26.04.1; otras versiones de Ubuntu o distribuciones requieren prueba en destino.)*

```bash
sudo apt update
sudo apt install -y python3 python3-psutil systemd xdg-utils \
  python3-gi gir1.2-gtk-3.0 gir1.2-webkit2-4.1 \
  bubblewrap pciutils usbutils
```

- `python3-gi`, `gir1.2-gtk-3.0` y `gir1.2-webkit2-4.1` solo son necesarios para la ventana nativa de escritorio (`./launch.py`).
- `bubblewrap` habilita el aislamiento real en el modo Terminal Educativo/Sandbox.

### 3. Ejecutar desde el código fuente

#### Opción A — Arranque directo (ideal para desarrollo e IDEs con IA)
Levanta el backend, el frontend (`v2/`) y la base SQLite directamente en tu terminal sin configurar `systemd`:

```bash
python3 ./abrir.py
```

#### Opción B — Modo escritorio con servicio `systemd` de usuario
Configura el servicio de usuario apuntando a la ruta real donde clonaste el repositorio (sustituye `/ruta/a/russel-system-management`):

```bash
mkdir -p ~/.config/systemd/user
sed "s|%h/Russel-System-Map|/ruta/a/russel-system-management|g" deployment/russel-map-web.service > ~/.config/systemd/user/russel-map-web.service
systemctl --user daemon-reload
systemctl --user enable --now russel-map-web.service
```

Después abre la aplicación:

```bash
./launch.py           # Ventana nativa GTK / WebKit2
./launch.py --browser # Pestaña en navegador local (127.0.0.1:18763)
```

### 4. Comprobar funcionamiento y ejecutar pruebas

```bash
./rsm check                                           # Comprobar integridad SQLite y claves foráneas
python3 -m compileall -q rsm_core launch.py abrir.py  # Comprobar sintaxis Python
python3 -m unittest discover -s tests -p "test_*.py" -v  # Ejecutar suite unitaria aislada
```

## Documentación

- [English (README.md)](README.md)
- [Arquitectura](ARCHITECTURE.md)
- [Russel Context Engine 2.0](RCE.md)
- [Component Intelligence Engine](CIE.md)
- [Seguridad](SECURITY.md)
- [Contribución](CONTRIBUTING.md)
- [Historial de cambios](CHANGELOG.md)

## Estado Beta Pública y Limitaciones Conocidas

- **Estado (`v3.0.0-beta.1`)**: Beta experimental. No está certificada como libre de vulnerabilidades.
- **Proveedores de IA externos**: Deshabilitados por defecto en el backend por privacidad (`RSM_ALLOW_EXTERNAL_AI=1` para habilitarlos bajo tu responsabilidad). Ollama local funciona de forma predeterminada.
- **Terminal Sandbox**: Fallo seguro (deshabilitado) si Bubblewrap no dispone de *user namespaces*.
- **Inspección de archivos**: Nivel 1 (`metadata_only`) por defecto (`RSM_ALLOW_PROJECT_INSPECT=1` para análisis estructural autorizado).
- **Múltiples GPUs**: La asociación de métricas en sistemas multi-GPU tiene limitaciones conocidas en desarrollo.

## Licencias de Terceros y Licencia del Proyecto

- **Iconos Lucide** (`v2/vendor/lucide.min.js`): Licencia ISC — ver [v2/LICENSE](v2/LICENSE).
- **Licencia del proyecto**: GNU General Public License v3.0 (GPL-3.0) — ver [LICENSE](LICENSE).
