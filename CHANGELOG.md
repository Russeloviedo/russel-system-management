# Changelog

## [v3.0.0-beta.1] — 2026-12-25
### Cambio de identidad
- El proyecto pasa oficialmente de **Russel System Map** a **Russel System Management (RSM)**.
- Se conservan intactos los identificadores internos, rutas de almacenamiento, unidades `systemd`, comandos CLI (`./rsm`) y compatibilidad con instalaciones anteriores.
- Repositorio público recomendado: `russel-system-management`.

### Agregado y corregido
- **Russel Context Engine 2.0 (`rsm_core/rce/`)** y **Component Intelligence Engine (CIE)** con bloque superior de Relevancia detectada, 30+ perfiles especializados y analizadores seguros de archivos en solo lectura.
- **Seguridad**: Sandbox fail-closed sin ejecución Bash insegura cuando falta `bwrap`; privacidad obligatoria en backend para proveedores externos (incluyendo IPv6 comprimidas); política de acceso a archivos de 3 niveles (`O_NOFOLLOW` + `fstat()`).
- **Estabilidad**: aislamiento total del modo Demo, caché por proveedor/archivo/permisos, validación estricta de respaldos `schema: 3` y motor de riesgo conservador.
