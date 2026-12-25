#!/usr/bin/python3
"""Punto de entrada original. La interfaz V1 sigue en index.html."""

import sys

from rsm_core.api import serve
from rsm_core.inventory import inventory
from rsm_core.store import connect, get, init

if __name__ == "__main__":
    if "--scan" in sys.argv:
        init()
        inventory()
        with connect() as c:
            print(get(c, "sync"))
    else:
        serve("--server" in sys.argv)
