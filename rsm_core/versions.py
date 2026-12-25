"""Consulta pública explícita de UN nombre. No envía inventarios ni llama a modelos."""

import json
import re
import urllib.parse
import urllib.request

from rsm_core.store import connect, now, row, write


def check_version(id):
    with connect() as c:
        r = row(c, id)
    if not r:
        raise ValueError("No existe el componente")
    name = r["name"]
    src = r["source"]
    urls = {
        "pip": "https://pypi.org/pypi/",
        "npm": "https://registry.npmjs.org/",
        "Ollama": "https://registry.ollama.ai/v2/",
        "Motor": "https://api.github.com/repos/ollama/ollama/releases/latest",
    }
    if (
        src not in urls
        or not re.fullmatch(r"[@a-zA-Z0-9_.:/-]{1,140}", name)
        or ".." in name
    ):
        raise ValueError("Fuente no compatible")
    url = urls[src]
    q = urllib.parse.quote(name, safe="")
    if src == "pip":
        url += q + "/json"
    if src == "npm":
        url += q + "/latest"
    if src == "Ollama":
        model, tag = name.rsplit(":", 1)
        if "/" not in model:
            model = "library/" + model
        url += model + "/manifests/" + urllib.parse.quote(tag, safe="")
    req = urllib.request.Request(
        url,
        method="HEAD" if src == "Ollama" else "GET",
        headers={
            "Accept": "application/vnd.docker.distribution.manifest.v2+json"
            if src == "Ollama"
            else "application/json"
        },
    )
    with urllib.request.build_opener(urllib.request.HTTPRedirectHandler()).open(
        req, timeout=7
    ) as response:
        if src == "Ollama":
            value = response.headers.get("Docker-Content-Digest", "").split(":")[-1][
                :12
            ]
        else:
            data = json.loads(response.read(5_000_000))
            if src == "pip":
                value = data["info"]["version"]
            if src == "npm":
                value = data["version"]
            if src == "Motor":
                value = data["tag_name"].lstrip("v")
    if not value:
        raise ValueError("La fuente no publicó una versión comprobable")
    with connect() as c:
        c.execute("begin immediate")
        r = row(c, id)
        a = json.loads(r["auto"])
        a.update(published=value, checked=now(), updateSource=urls[src])
        write(c, id, r["name"], r["kind"], src, a, stamp=r["seen"])
    return value
