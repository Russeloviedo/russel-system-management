# Guía de Contribución (CONTRIBUTING.md)

1. Trabaja siempre con `RSM_DATA` apuntando a un directorio temporal en pruebas.
2. Conserva intactos los archivos V1 en raíz (`index.html`, `app.js`, `flow.js`, `flow.css`, `snapshot.js`, `v1.py`).
3. Ejecuta toda la suite antes de proponer cambios:
   ```bash
   python3 -m unittest discover -s tests -p "test_*.py" -v
   ```
4. La licencia definitiva del repositorio público queda pendiente de aprobación del autor.
