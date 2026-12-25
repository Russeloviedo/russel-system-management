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

## Inicio rápido

```bash
./launch.py           # Ventana nativa GTK / WebKit2
./launch.py --browser # Pestaña en navegador local (127.0.0.1:18763)
./rsm check           # Comprobar integridad SQLite y claves foráneas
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
