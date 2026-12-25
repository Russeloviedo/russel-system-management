#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
out="${1:-$HOME/Documentos/Russel-System-Map-V3-Ubuntu}"
mkdir -p "$out"
out=$(realpath "$out")
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
root=$tmp/pkg
base=/usr/lib/russel-system-map
app=$root$base
units=$root/usr/lib/systemd/user
pkg=russel-system-map_3.0-1_all.deb
install -d "$app/rsm_core" "$app/rsm_core/rce" "$app/rsm_core/rce/component_intelligence" "$app/rsm_core/rce/collectors" "$app/rsm_core/rce/collectors/files" "$app/v2/styles" "$app/v2/js" "$app/v2/vendor" "$units" "$root/DEBIAN" "$root/usr/bin" "$root/usr/share/applications" "$root/usr/share/doc/russel-system-map"
install -m644 rsm_core/*.py "$app/rsm_core/"
install -m644 rsm_core/rce/*.py "$app/rsm_core/rce/"
install -m644 rsm_core/rce/component_intelligence/*.py "$app/rsm_core/rce/component_intelligence/"
install -m644 rsm_core/rce/collectors/*.py "$app/rsm_core/rce/collectors/"
install -m644 rsm_core/rce/collectors/files/*.py "$app/rsm_core/rce/collectors/files/"
install -m755 launch.py abrir.py rsm "$app/"
install -m644 v2/{index.html,icon.svg,LICENSE} "$app/v2/"
install -m644 v2/styles/*.css "$app/v2/styles/"
install -m644 v2/js/*.js "$app/v2/js/"
install -m644 v2/vendor/*.js "$app/v2/vendor/"
install -m644 v2/LICENSE "$root/usr/share/doc/russel-system-map/copyright"
# El único proyecto externo al HOME permitido es la aplicación empaquetada.
python3 - "$app/rsm_core/inventory.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1])
s=p.read_text()
a=s.index('        if (\n            not p.is_absolute()',s.index('    for key, p in paths.items():'))
b=s.index('            continue',a)
s=s[:a]+'''        if (key != "map" or p != ROOT) and (
            not p.is_absolute()
            or not p.is_dir()
            or not p.is_relative_to(HOME)
            or not p.resolve().is_relative_to(HOME)
            or p.resolve() == HOME
            or any(s.startswith(".") for s in p.relative_to(HOME).parts)
        ):
'''+s[b:]
a=s.index('                if id == "access":')
b=s.index('                if s in ("dpkg"',a)
s=s[:a]+s[b:]
p.write_text(s)
PY
install -Dm644 deployment/russel-map-login.desktop "$root/etc/xdg/autostart/russel-map-login.desktop"
for file in deployment/russel-map-*.service; do
    sed "s|%h/Russel-System-Map|$base|g" "$file" > "$units/${file##*/}"
done
sed -e "s|^Exec=.*|Exec=/usr/bin/russel-system-map|" -e "s|^Icon=.*|Icon=$base/v2/icon.svg|" deployment/russel-system-map.desktop > "$root/usr/share/applications/russel-system-map.desktop"
for cmd in rsm russel-system-map; do
    file=rsm
    if [[ $cmd == russel-system-map ]]; then file=launch.py; fi
    printf '#!/bin/sh\nexec /usr/bin/python3 -E -s "%s/%s" "$@"\n' "$base" "$file" > "$root/usr/bin/$cmd"
    chmod 755 "$root/usr/bin/$cmd"
done
cat > "$root/DEBIAN/control" <<'EOF'
Package: russel-system-map
Version: 3.0-1
Architecture: all
Section: utils
Priority: optional
Maintainer: Russel System Management <maintainer@example.org>
Depends: python3 (>= 3.10), python3-psutil, systemd, libpam-systemd, libglib2.0-bin, xdg-utils
Recommends: pciutils, usbutils, python3-gi, gir1.2-gtk-3.0, gir1.2-webkit2-4.1
Description: Russel System Management (RSM) · administración inteligente de sistemas Linux
 Administración inteligente de sistemas Linux, diagnóstico e ingeniería de contexto
 para inteligencia artificial (anteriormente Russel System Map).
EOF
cat > "$out/INSTALAR.txt" <<'EOF'
Russel System Management (RSM) · Ubuntu de escritorio

Para Ubuntu 22.04, 24.04 y 26.04 con Python 3.10 o posterior, systemd
de usuario y navegador predeterminado. GNOME recomendado. Preparado en
Ubuntu 26.04.1. Otras versiones y escritorios requieren prueba en destino.
Se necesita conexión si faltan dependencias. No requiere Ollama ni proveedores externos.

1. Copia esta carpeta al otro equipo. Si recibiste un ZIP, extráelo.
2. Abre una terminal en la carpeta y ejecuta

   sha256sum -c SHA256SUMS
   sudo apt install ./russel-system-map_3.0-1_all.deb
   systemctl --user daemon-reload

3. Abre Russel System Management desde Aplicaciones o ejecuta russel-system-map
   sin sudo. Pulsa Revisar inventario. El navegador usa un enlace de
   un solo uso en 127.0.0.1, puerto 18763. No compartas ese enlace.
4. Comprueba la base con rsm check. Debe indicar integrity ok y foreignKeys 0.

El inventario se revisa al iniciar sesión gráfica y al pulsar Revisar inventario.

La base de cada usuario reside en ~/.local/share/russel-system-map/.
El paquete no contiene inventarios personales. Si ya existe una instalación
manual con servicios del mismo nombre, haz una copia con ./rsm backup y revisa
los servicios de ~/.config/systemd/user/ antes de instalar. Tienen prioridad.
Para conservar un inventario nuevo evita importar datos de otro equipo.

Si el navegador no abre, revisa systemctl --user status russel-map-web.service
y comprueba que el puerto 18763 esté libre. No ejecutes la aplicación con sudo.

Para desinstalar, en tu sesión ejecuta

   systemctl --user stop russel-map-web.service russel-map-inventory.service
   sudo apt remove russel-system-map
   systemctl --user daemon-reload

La desinstalación conserva la base personal.
EOF
sed -n '1p;/^## Niveles de información/,/^## Datos y restauración/{/^## Datos y restauración/!p};/^## Plan de trabajo/,$p' README.es.md > "$out/USO.md"
install -m644 "$out/INSTALAR.txt" "$out/USO.md" "$root/usr/share/doc/russel-system-map/"
chmod 755 "$root"
dpkg-deb --root-owner-group -Zxz --build "$root" "$out/$pkg"
cd "$out"
sha256sum "$pkg" > SHA256SUMS
python3 -m zipfile -c ../Russel-System-Map-V3-Ubuntu.zip "$pkg" SHA256SUMS INSTALAR.txt USO.md
