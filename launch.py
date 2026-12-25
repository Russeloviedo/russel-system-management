#!/usr/bin/python3
"""Lanza Russel System Management (RSM) en ventana de escritorio (WebKitGTK) o navegador."""

import os
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

from rsm_core.api import HOST
from rsm_core.store import BASE, ROOT


def get_ticket():
    endpoint = Path(os.environ["XDG_RUNTIME_DIR"]) / "russel-map.sock"
    subprocess.run(
        ["systemctl", "--user", "start", "russel-map-web.service"], check=True
    )
    for _ in range(60):
        try:
            with socket.socket(socket.AF_UNIX) as client:
                client.settimeout(2)
                client.connect(str(endpoint))
                client.sendall(b"ticket")
                ticket = client.recv(128).decode("ascii")
                if not ticket:
                    raise RuntimeError("Servicio sin autorización de inicio")
                return ticket
        except (ConnectionRefusedError, FileNotFoundError):
            time.sleep(0.1)
    raise RuntimeError("Comprueba systemctl --user status russel-map-web.service")


def open_desktop(url):
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import Gio, GLib, Gtk, WebKit2

    GLib.set_prgname("russel-system-map")
    app = Gtk.Application(
        application_id="local.russel.SystemMap",
        flags=Gio.ApplicationFlags.FLAGS_NONE,
    )
    state = {"win": None}

    def on_download(ctx, download):
        def on_dest(dl, suggested):
            dialog = Gtk.FileChooserNative.new(
                "Guardar archivo",
                state["win"],
                Gtk.FileChooserAction.SAVE,
                "Guardar",
                "Cancelar",
            )
            dialog.set_current_name(suggested or "export.json")
            dialog.set_do_overwrite_confirmation(True)
            if dialog.run() == Gtk.ResponseType.ACCEPT:
                dl.set_destination(dialog.get_uri())
            else:
                dl.cancel()
            dialog.destroy()
            return True

        download.connect("decide-destination", on_dest)

    def on_activate(application):
        if state["win"] is not None:
            state["win"].present()
            return

        data_dir = BASE / "webview"
        data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        manager = WebKit2.WebsiteDataManager(
            base_data_directory=str(data_dir),
            base_cache_directory=str(data_dir / "cache"),
        )
        ctx = WebKit2.WebContext.new_with_website_data_manager(manager)
        ctx.connect("download-started", on_download)

        view = WebKit2.WebView.new_with_context(ctx)
        settings = view.get_settings()
        settings.set_enable_developer_extras(False)
        settings.set_enable_html5_local_storage(True)

        origin = f"http://{HOST}/"

        def on_policy(wv, decision, dtype):
            if dtype in (
                WebKit2.PolicyDecisionType.NAVIGATION_ACTION,
                WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION,
            ):
                uri = decision.get_navigation_action().get_request().get_uri()
                if uri and not uri.startswith(origin) and not uri.startswith("blob:"):
                    decision.ignore()
                    Gio.AppInfo.launch_default_for_uri(uri, None)
                    return True
            return False

        view.connect("decide-policy", on_policy)
        view.load_uri(url)

        win = Gtk.ApplicationWindow(application=application, title="Russel System Management (RSM)")
        win.set_default_size(1360, 840)
        icon = ROOT / "v2" / "icon.svg"
        if icon.exists():
            try:
                win.set_icon_from_file(str(icon))
            except Exception:
                pass
        win.add(view)
        win.maximize()
        win.show_all()
        state["win"] = win

    app.connect("activate", on_activate)
    return app.run(None)


def main():
    url = f"http://{HOST}/#open-{get_ticket()}"
    if "--browser" not in sys.argv:
        try:
            sys.exit(open_desktop(url))
        except ImportError:
            pass
    webbrowser.open(url)


if __name__ == "__main__":
    main()
