"""Chat interactivo sin persistencia de mensajes ni herramientas de ejecución."""
import http.client
import json
import os
import urllib.parse

from rsm_core.store import BASE

KEYS_FILE = BASE / "ai_keys.json"

HOSTS = {
    "openai": "api.openai.com",
    "claude": "api.anthropic.com",
    "nvidia": "integrate.api.nvidia.com",
    "gemini": "generativelanguage.googleapis.com",
}


def load_keys():
    try:
        if KEYS_FILE.exists():
            data = json.loads(KEYS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {str(k): str(v) for k, v in data.items() if isinstance(v, str) and v}
    except Exception:
        pass
    return {}


def key_status():
    return {"saved": sorted(load_keys().keys())}


def save_key(provider, key):
    prov = str(provider or "").strip().lower()
    if prov == "codex":
        prov = "openai"
    if prov not in HOSTS:
        raise ValueError("Proveedor desconocido.")
    k = str(key or "").strip()
    keys = load_keys()
    if not k:
        keys.pop(prov, None)
    else:
        if not k.isascii() or not k.isprintable() or len(k) > 1024:
            raise ValueError("Formato de clave API no válido.")
        keys[prov] = k
    BASE.mkdir(mode=0o700, parents=True, exist_ok=True)
    KEYS_FILE.write_text(json.dumps(keys, ensure_ascii=False, indent=2), encoding="utf-8")
    os.chmod(KEYS_FILE, 0o600)
    return {"saved": sorted(keys.keys())}


def request(provider, path, data=None, headers=None):
    if provider == "local":
        conn = http.client.HTTPConnection("127.0.0.1", 11434, timeout=180 if data else 4)
    else:
        host = HOSTS.get(provider)
        if not host:
            raise ValueError("Proveedor desconocido.")
        conn = http.client.HTTPSConnection(host, timeout=120)
    try:
        conn.request("POST" if data else "GET", path, json.dumps(data) if data else None,
                     {"Content-Type": "application/json", **(headers or {})})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f"El proveedor respondió HTTP {response.status}. Revisa el modelo, la clave y la cuota.")
        return json.loads(response.read(4 * 1024 * 1024))
    except (OSError, http.client.HTTPException, json.JSONDecodeError, UnicodeError):
        raise ValueError("Sin respuesta válida del proveedor. Comprueba la conexión e inténtalo de nuevo.") from None
    finally:
        conn.close()


def models():
    return [m["name"] for m in request("local", "/api/tags")["models"]
            if not m.get("remote_host") and not m.get("remote_model")
            and not m["name"].endswith(("-cloud", ":cloud"))]


def reply(p):
    provider, model, messages = p["provider"], p["model"], p["messages"]
    if not isinstance(model, str) or not model.strip() or len(model) > 200:
        raise ValueError("Selecciona un modelo válido.")
    if not 1 <= len(messages) <= 21 or len(messages) % 2 != 1:
        raise ValueError("Historial no válido.")
    for i, m in enumerate(messages):
        if (set(m) != {"role", "content"} or m["role"] != ("assistant" if i % 2 else "user")
                or not isinstance(m["content"], str) or not m["content"].strip()):
            raise ValueError("Mensaje no válido.")
    if sum(len(m["content"]) for m in messages) > 60000:
        raise ValueError("Contexto demasiado largo. Inicia un chat nuevo.")
    if provider == "local":
        if model not in models():
            raise ValueError("Actualiza la lista de Ollama.")
        result = request(provider, "/api/chat", dict(model=model, messages=messages, stream=False))
        answer = result["message"]["content"]
    else:
        key = str(p.get("key") or "").strip() or load_keys().get(provider, "")
        if not key or not key.isascii() or not key.isprintable() or len(key) > 1024:
            raise ValueError("Revisa tu clave API.")
        if provider == "claude":
            result = request(provider, "/v1/messages", dict(model=model, messages=messages, max_tokens=4096),
                             {"x-api-key": key, "anthropic-version": "2023-06-01"})
            parts = result["content"]
            answer = "\n".join(c["text"] for c in parts if c["type"] in ("text", "output_text"))
        elif provider == "openai":
            result = request(provider, "/v1/responses", dict(model=model, input=messages, store=False),
                             {"Authorization": "Bearer " + key})
            parts = [c for item in result["output"] if item["type"] == "message" for c in item["content"]]
            answer = "\n".join(c["text"] for c in parts if c["type"] in ("text", "output_text"))
        elif provider == "nvidia":
            result = request(provider, "/v1/chat/completions", dict(model=model, messages=messages, stream=False),
                             {"Authorization": "Bearer " + key})
            try:
                answer = result["choices"][0]["message"]["content"] or ""
            except (KeyError, IndexError, TypeError):
                answer = ""
        elif provider == "gemini":
            safe_model = urllib.parse.quote(model.strip().removeprefix("models/"), safe=".-_")
            contents = [
                {"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
                for m in messages
            ]
            result = request(provider, f"/v1beta/models/{safe_model}:generateContent",
                             dict(contents=contents), {"x-goog-api-key": key})
            try:
                parts = result["candidates"][0]["content"]["parts"]
            except (KeyError, IndexError, TypeError):
                parts = []
            answer = "\n".join(c["text"] for c in parts if isinstance(c, dict) and isinstance(c.get("text"), str))
        else:
            raise ValueError("Proveedor desconocido.")
    if not answer.strip():
        raise ValueError("El modelo no devolvió texto.")
    return answer
