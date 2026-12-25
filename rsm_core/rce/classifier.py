"""Clasificador semántico jerárquico basado en metadatos estructurados y evidencias (RCE 2.0)."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from rsm_core.store import node, row

_NET_IFACE_RE = re.compile(r"^(eth\d+|en[opsx]\w+|wl[a-z0-9]+|wlan\d+|tailscale\d+|tun\d+|tap\d+|br-\w+|docker\d+|veth\w+)$", re.I)

_FILE_EXT_MAP = {
    ".py": ("Python", "Módulo o script Python"),
    ".js": ("JavaScript", "Módulo o script JavaScript"),
    ".mjs": ("JavaScript", "Módulo ES JavaScript"),
    ".ts": ("JavaScript", "Código TypeScript"),
    ".html": ("HTML", "Documento o plantilla HTML"),
    ".htm": ("HTML", "Documento HTML"),
    ".css": ("CSS", "Hoja de estilos CSS"),
    ".json": ("JSON", "Datos o configuración JSON"),
    ".sqlite": ("SQLite", "Base de datos SQLite"),
    ".sqlite3": ("SQLite", "Base de datos SQLite"),
    ".db": ("SQLite", "Base de datos local"),
    ".sh": ("Shell", "Script de shell Bash/POSIX"),
    ".bash": ("Shell", "Script Bash"),
    ".conf": ("Configuraciones", "Archivo de configuración"),
    ".ini": ("Configuraciones", "Archivo de configuración INI"),
    ".toml": ("Configuraciones", "Archivo de configuración TOML"),
    ".yaml": ("Configuraciones", "Archivo de configuración YAML"),
    ".yml": ("Configuraciones", "Archivo de configuración YAML"),
    ".service": ("Servicio systemd", "Unidad de servicio systemd"),
    ".deb": ("Ejecutables", "Instalador de paquete Debian (.deb)"),
    ".md": ("Documentos", "Documentación Markdown"),
    ".txt": ("Documentos", "Documento de texto"),
    ".pdf": ("Documentos", "Documento PDF"),
    ".log": ("Registros de eventos", "Registro de eventos (log)"),
    ".crash": ("Registros de eventos", "Volcado de fallo Apport"),
}


def resolve_target(c, target: dict[str, Any] | str) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    if isinstance(target, str):
        t = {"id": target}
    else:
        t = dict(target or {})
    nid = str(t.get("id") or t.get("node") or "").strip()
    r = row(c, nid) if nid else None
    n = node(r) if r else None
    return n, t


def classify_component(c, target: dict[str, Any] | str) -> dict[str, Any]:
    n, meta = resolve_target(c, target)
    nid = str(meta.get("id") or meta.get("node") or (n["id"] if n else "")).strip()
    page = str(meta.get("page") or "")
    label = str((n or {}).get("name") or meta.get("label") or nid or "Elemento")
    kind = (n or {}).get("kind") or meta.get("kind") or ""
    source = (n or {}).get("source") or meta.get("source") or ""
    cat_meta = ((n or {}).get("category") or "").lower()
    pkg = ((n or {}).get("package") or "").lower()
    path_str = str((n or {}).get("path") or meta.get("path") or "")
    bus = str((n or {}).get("bus") or "").lower()
    desc = str((n or {}).get("desc") or (n or {}).get("why") or "").lower()
    evidences: list[str] = []

    def out(cat, sub, specific_type, fn, conf, provisional, reason, nav_lvl="componente"):
        return {
            "category": cat,
            "subcategory": sub,
            "specific_type": specific_type,
            "navigation_level": nav_lvl,
            "primary_function": fn,
            "confidence": conf,
            "provisional": provisional,
            "confirmed": not provisional,
            "evidences": evidences,
            "reason": reason,
            # Compatibilidad con RCE 1.x
            "signals": evidences,
        }

    # 1. Nodo raíz / vista general
    if nid in ("map", "Vista general", "Arquitectura") or (page == "Vista general" and not nid):
        evidences.append("Identificador raíz del mapa")
        return out("Mi computadora", "Equipo completo", "Sistema local", "Visión global del hardware, OS, servicios, aplicaciones y proyectos.", "Alta", False, "Nodo raíz del inventario RSM", "mi_computadora")

    # 2. Interfaces de red (prioridad sobre Hardware aunque venga etiquetado como Hardware/PCI)
    if (
        kind == "Red"
        or nid.startswith("net:")
        or _NET_IFACE_RE.match(label)
        or any(x in f"{label} {desc}".lower() for x in ("ethernet", "network controller", "wi-fi", "wireless", "realtek r8169", "tailscale", "interfaz de red"))
    ):
        evidences.append(f"Protocolo/interfaz de red detectada ({kind or label})")
        if "wifi" in f"{label} {desc}".lower() or "wireless" in desc or label.lower().startswith(("wl", "wlan")):
            sub = "Inalámbrica (Wi-Fi)"
        elif "tailscale" in label.lower() or "tun" in label.lower() or "vpn" in desc:
            sub = "VPN"
        elif "docker" in label.lower() or "br-" in label.lower() or "veth" in label.lower():
            sub = "Red virtual / Contenedores"
        else:
            sub = "Ethernet / Física"
        return out("Redes", sub, "Interfaz de red", "Conectividad de red física o virtual", "Alta", False, "Identificado por tipo de interfaz/controlador de red")

    # 3. Archivos y directorios (por página Archivos, acción o extensión reconocida sin nodo)
    if page == "Archivos" or meta.get("action") in ("folder", "file") or (not n and (path_str.startswith("/") or Path(label).suffix.lower() in _FILE_EXT_MAP)):
        p = Path(path_str or (nid if nid.startswith("/") else label))
        ext = p.suffix.lower()
        evidences.append(f"Ruta/extensión ({ext or 'directorio'})")
        if meta.get("action") == "folder" or (p.exists() and p.is_dir()):
            sub, fn = "Directorios", "Carpeta del sistema de archivos"
        elif ext in _FILE_EXT_MAP:
            sub, fn = _FILE_EXT_MAP[ext]
        elif p.exists() and os.access(p, os.X_OK):
            sub, fn = "Ejecutables", "Archivo ejecutable"
        else:
            return out("Archivos", "Desconocido", "Archivo", "Archivo cuya función requiere inspección autorizada", "Baja", True, "Extensión o formato no catalogado", "archivo")
        return out("Archivos", sub, f"Archivo {sub}", fn, "Alta", False, f"Clasificado por extensión verificada ({ext or 'dir'})", "archivo")

    # 4. Secciones / ramas sin nodo concreto
    if not n:
        area_map = {
            "Hardware": ("Hardware", "Componentes físicos", "Hardware", "Diagnóstico y capacidad física del equipo"),
            "Sistema operativo": ("Sistema operativo", "Núcleo y entorno Linux", "Sistema operativo", "Base del sistema operativo y paquetería"),
            "Aplicaciones": ("Aplicaciones", "Software de usuario", "Aplicaciones", "Programas instalados y paquetes"),
            "Servicios": ("Servicios", "Demonios y unidades systemd", "Servicios", "Servicios en segundo plano"),
            "Inteligencia artificial": ("Inteligencia artificial", "Modelos y motores IA", "IA", "Modelos locales y proveedores"),
            "Proyectos": ("Proyectos", "Repositorios y desarrollo", "Proyectos", "Proyectos activos y tareas"),
            "Redes": ("Redes", "Conectividad e interfaces", "Redes", "Interfaces IP, puertos y VPN"),
            "Seguridad": ("Seguridad", "Protección y auditoría", "Seguridad", "Firewall, usuarios, permisos y respaldos"),
            "Docker": ("Docker", "Contenedores Docker", "Docker", "Contenedores, imágenes y volúmenes"),
            "Archivos": ("Archivos", "Explorador de archivos", "Archivos", "Carpetas y documentos locales"),
        }
        if label in area_map:
            cat, sub, stype, fn = area_map[label]
            evidences.append(f"Sección principal: {label}")
            return out(cat, sub, stype, fn, "Alta", False, "Sección del mapa principal", "categoria")
        parent_cat = page if page in area_map else "Desconocido"
        evidences.append(f"Subgrupo dentro de {page or 'mapa'}")
        return out(parent_cat, label, "Subcategoría", f"Subgrupo {label} en {page or 'el sistema'}", "Media" if parent_cat != "Desconocido" else "Baja", parent_cat == "Desconocido", "Navegación por rama", "subcategoria")

    # 5. Hardware, Sensores, Periféricos USB y Almacenamiento
    low = f"{label} {kind} {cat_meta} {pkg} {desc} {path_str}".lower()
    if kind == "Sensor" or nid.startswith("sensor:") or any(x in low for x in ("sensor", "térmic", "hwmon", "k10temp", "acpitz", "coretemp")):
        evidences.append(f"Sensor detectado ({kind or nid})")
        return out("Hardware", "Sensores", "Sensor hardware", "Monitorización térmica o eléctrica", "Alta", False, "Identificado como sensor hardware")

    if (bus == "usb" or "usb" in low or any(x in low for x in ("ratón", "mouse", "teclado", "keyboard", "webcam", "cámara", "impresora", "printer", "bluetooth"))) and not (
        kind in ("Almacenamiento", "Disco") or nid.startswith("disk:") or n.get("mountpoint") or any(x in low for x in ("nvme", "ssd", "hdd", "partici", "memoria usb", "pendrive", "gb", "gib", "tb"))
    ):
        evidences.append(f"Periférico USB ({kind or bus})")
        return out("Hardware", "Periféricos USB", "Periférico USB", "Periférico conectado por USB/Bluetooth", "Alta", False, "Identificado como periférico sin almacenamiento de bloques")

    if kind in ("Almacenamiento", "Disco") or nid.startswith(("disk:", "usb:")) or any(x in low for x in ("nvme", "sata", "ssd", "hdd")) or (n.get("mountpoint") and kind == "Hardware"):
        evidences.append(f"Metadatos de almacenamiento (bus={bus or 'n/d'})")
        if "nvme" in low:
            sub = "NVMe"
        elif bus == "usb" or n.get("removable") or "usb" in low:
            sub = "Dispositivos USB"
        elif "ssd" in low:
            sub = "SSD"
        else:
            sub = "HDD"
        return out("Almacenamiento", sub, f"Unidad {sub}", "Almacenamiento de bloques y sistemas de archivos", "Alta", False, "Identificado por bus/nodo de bloque")

    if kind == "Hardware" or nid in ("cpu", "gpu", "ram", "board") or nid.startswith("sensor:"):
        evidences.append(f"kind={kind}, source={source}")
        if nid == "cpu" or any(x in low for x in ("ryzen", "intel core", "xeon", "procesador", "cpu")):
            return out("Hardware", "Procesador", "CPU", "Unidad central de procesamiento", "Alta", False, "Identificador/modelo de procesador")
        if nid == "gpu" or any(x in low for x in ("radeon", "nvidia", "geforce", "amdgpu", "vram", "gpu")):
            return out("Hardware", "GPU", "Tarjeta gráfica", "Aceleración gráfica y cómputo paralela", "Alta", False, "Identificador/controlador de GPU")
        if nid == "ram" or "memoria" in low or "ram" in low:
            return out("Hardware", "Memoria RAM", "Memoria principal", "Memoria física de trabajo del sistema", "Alta", False, "Identificador de RAM")
        if nid == "board" or any(x in low for x in ("placa", "motherboard", "dmi", "gigabyte", "asus", "msi")):
            return out("Hardware", "Placa madre", "Placa base", "Placa madre y firmware BIOS/UEFI", "Alta", False, "Identificador DMI/placa")
        if "monitor" in low or "display" in low:
            return out("Hardware", "Monitores", "Monitor", "Dispositivo de salida visual", "Alta", False, "Metadatos de pantalla")
        if "sensor" in low or "hwmon" in low:
            return out("Hardware", "Sensores", "Sensor hardware", "Monitorización térmica y eléctrica", "Alta", False, "Metadatos hwmon")
        return out("Hardware", "Hardware general", "Dispositivo físico", "Dispositivo hardware detectado", "Media", True, "Sin subtipo hardware específico")

    # 6. Inteligencia artificial
    if kind in ("Modelo", "IA", "Motor IA", "Proveedor") or source in ("Ollama", "IA") or nid == "ollama" or "ollama" in low:
        evidences.append(f"source={source}, kind={kind}")
        if nid == "ollama" or kind == "Motor IA" or ("ollama" in low and kind != "Modelo"):
            sub = "Motores de inferencia"
        elif kind == "Proveedor" or any(x in low for x in ("openai", "anthropic", "claude", "gemini", "nvidia")):
            sub = "Proveedores externos"
        elif any(x in low for x in ("coder", "codellama", "deepseek-coder", "starcoder")):
            sub = "Modelos de programación"
        elif any(x in low for x in ("flux", "sdxl", "stable-diffusion", "nano banana")):
            sub = "Generadores de imágenes"
        elif any(x in low for x in ("sora", "veo", "wan", "kling")):
            sub = "Generadores de video"
        else:
            sub = "Modelos locales"
        return out("Inteligencia artificial", sub, kind or sub, "Modelo o motor de inteligencia artificial", "Alta", False, "Identificado por metadatos de IA/Ollama")

    # 7. Seguridad
    if kind == "Seguridad" or "seguridad" in cat_meta or pkg in ("ufw", "openssh-server", "apparmor", "fail2ban", "sudo", "polkitd"):
        evidences.append(f"Metadatos de seguridad (pkg={pkg or kind})")
        if "ufw" in low or "firewall" in low:
            sub = "Firewall"
        elif "backup" in low or "respaldo" in low:
            sub = "Copias de seguridad"
        elif any(x in low for x in ("ssh", "pam", "polkit", "sudo", "auth")):
            sub = "Autenticación"
        elif "cert" in low or "tls" in low:
            sub = "Certificados"
        else:
            sub = "Permisos"
        return out("Seguridad", sub, "Componente de seguridad", "Protección, control de acceso o auditoría", "Alta", False, "Identificado por paquete/categoría de seguridad")

    # 8. Proyectos, Servicios, Contenedores, Aplicaciones
    if kind == "Proyecto":
        evidences.append(f"path={path_str}")
        return out("Proyectos", n.get("family") or "Proyecto de software", "Proyecto", n.get("why") or "Proyecto de desarrollo local", "Alta", False, "Registrado como Proyecto en inventario", "proyecto")

    if kind == "Servicio":
        evidences.append(f"unit={label}")
        return out("Servicios", "Unidad systemd", "Servicio", n.get("why") or "Servicio gestionado por systemd", "Alta", False, "Unidad systemd registrada")

    if kind == "Contenedor" or source == "Docker":
        evidences.append(f"source={source}")
        return out("Docker", "Contenedor / Imagen", "Docker", "Contenedor o recurso Docker", "Alta", False, "Detectado por recolector Docker")

    if kind in ("Biblioteca", "Paquete", "Dependencia"):
        evidences.append(f"pkg={pkg or label}")
        return out("Aplicaciones", "Bibliotecas" if kind == "Biblioteca" else "Dependencias", kind, "Dependencia o biblioteca compartida", "Alta", False, "Paquete/biblioteca de sistema")

    if kind in ("Aplicación", "Herramienta"):
        evidences.append(f"kind={kind}, pkg={pkg or 'n/d'}")
        if any(x in low for x in ("firefox", "chrome", "chromium", "brave")):
            sub = "Navegadores"
        elif any(x in low for x in ("code", "vscode", "vim", "neovim", "gedit")):
            sub = "Editores"
        elif any(x in low for x in ("git", "python", "node", "gcc", "desarrollo")):
            sub = "Herramientas de desarrollo"
        elif any(x in low for x in ("vlc", "obs", "gimp", "ffmpeg", "multimedia")):
            sub = "Aplicaciones multimedia"
        elif any(x in low for x in ("update-manager", "gnome-disk", "synaptic", "administración")):
            sub = "Herramientas administrativas"
        else:
            sub = "Aplicación general"
        return out("Aplicaciones", sub, "Aplicación", n.get("why") or n.get("desc") or "Aplicación instalada", "Alta" if sub != "Aplicación general" else "Media", sub == "Aplicación general", "Metadatos de aplicación")

    if kind in ("Sistema", "Sistema operativo"):
        evidences.append(f"kind={kind}")
        return out("Sistema operativo", "Núcleo y entorno Linux", kind, n.get("why") or "Componente del sistema operativo", "Alta", False, "Metadatos del sistema")

    evidences.append("Metadatos insuficientes")
    return out("Desconocido", "Clasificación provisional", kind or "Desconocido", "Función no determinada con las evidencias actuales", "Baja", True, "Sin metadatos suficientes para confirmar función")
