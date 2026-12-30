"""Las IAs que puede usar Poso. Añadir otra compatible con OpenAI es una línea de esta tabla."""
import base64
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import NamedTuple

import httpx

from . import config


class Espera(Exception):
    """Sin cuota, sin clave o servicio caído: se reintenta más tarde y no cuenta como fallo del reel."""


class Rechazo(Exception):
    """La IA no ha dado una respuesta válida para este reel."""


class Motor(NamedTuple):
    titulo: str
    tipo: str              # gemini | anthropic | openai | programa
    url: str = ""          # en los programas, el comando
    modelo: str = ""       # vacío: hay que elegirlo (o, en los programas, el que ya usen)
    variable: str = ""     # variable del sistema donde suele estar la clave
    donde: str = ""        # dónde se saca la clave


MOTORES = {
    "gemini": Motor("Gemini", "gemini", "https://generativelanguage.googleapis.com", "gemini-3.5-flash-lite",
                    "GEMINI_API_KEY", "https://aistudio.google.com/apikey"),
    "claude": Motor("Claude, con clave", "anthropic", "https://api.anthropic.com", "claude-opus-5-6",
                    "ANTHROPIC_API_KEY", "https://platform.claude.com"),
    "openai": Motor("OpenAI, con clave", "openai", "https://api.openai.com/v1", "", "OPENAI_API_KEY",
                    "https://platform.openai.com/api-keys"),
    "opencode": Motor("OpenCode, con clave", "openai", "https://opencode.ai/inference/openai/v1", "", "OPENCODE_API_KEY",
                      "https://opencode.ai"),
    "openrouter": Motor("OpenRouter", "openai", "https://openrouter.ai/api/v1", "", "OPENROUTER_API_KEY",
                        "https://openrouter.ai/keys"),
    "ollama": Motor("Ollama, en tu ordenador", "openai", "http://localhost:11434/v1"),
    "otra": Motor("Otra compatible con OpenAI", "openai"),
    "claude-code": Motor("Claude Code", "programa", "claude"),
    "codex": Motor("Codex", "programa", "codex"),
    "opencode-app": Motor("OpenCode", "programa", "opencode"),
}


def actual() -> Motor:
    return MOTORES[config.IA]


def clave() -> str:
    return config.CLAVE or os.environ.get(actual().variable or "-", "")


def url() -> str:
    return (config.URL_IA or actual().url).rstrip("/")


def modelo() -> str:
    return config.MODELO or actual().modelo


def problema() -> str:
    """Qué falta para poder analizar, o vacío."""
    if config.IA not in MOTORES:
        return f"IA={config.IA} no existe. Vale: {', '.join(MOTORES)}" if config.IA else "Falta elegir la IA"
    m = actual()
    if m.tipo == "programa":
        if not shutil.which(m.url):
            return f"{m.titulo} no está instalado"
        # Una suscripción personal es para uno mismo: no se puede usar para dar servicio a otros
        return f"{m.titulo} es solo para uso personal: con PERMITIDOS=* usa una clave" if "*" in config.PERMITIDOS else ""
    if m.variable and not clave():
        return f"Falta la clave de {m.titulo.split(',')[0]} (IA_CLAVE)"
    if not modelo():
        return "Falta el modelo (IA_MODELO)"
    return "" if url() else "Falta la dirección (IA_URL)"


def pedir_http(metodo: str, direccion: str, **k) -> httpx.Response:
    try:
        r = httpx.request(metodo, direccion, timeout=180, **k)
    except httpx.HTTPError as e:
        raise Espera(type(e).__name__) from e
    if r.status_code < 400:
        return r
    try:
        d = r.json()
        detalle = str((d[0] if isinstance(d, list) else d)["error"]["message"])
    except (ValueError, KeyError, IndexError, TypeError):
        detalle = r.text
    aviso = f"{actual().titulo} responde {r.status_code}: {' '.join(detalle.split())[:200]}"
    # Clave, saldo, modelo o caída: no es culpa del reel. Gemini da un 400 cuando la clave no vale
    if "api key" in detalle.lower() or r.status_code in (401, 402, 403, 404, 408, 429) or r.status_code >= 500:
        raise Espera(aviso)
    raise Rechazo(aviso)


def preguntar(texto: str, fotos: list[bytes], esquema: dict) -> str:
    """El texto que contesta la IA. Para todas menos Gemini, que ve el vídeo entero (en ia.py)."""
    m = actual()
    try:
        if m.tipo == "programa":
            return _programa(m, texto, fotos)
        return _anthropic(texto, fotos, esquema) if m.tipo == "anthropic" else _openai(texto, fotos)
    except (KeyError, IndexError, TypeError, ValueError) as e:
        raise Rechazo(f"respuesta no válida ({type(e).__name__})") from e


def _b64(foto: bytes) -> str:
    return base64.b64encode(foto).decode()


def _foto_anthropic(foto: bytes) -> dict:
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": _b64(foto)}}


def _anthropic(texto: str, fotos: list[bytes], esquema: dict) -> str:
    r = pedir_http("POST", f"{url()}/v1/messages", headers={"x-api-key": clave(), "anthropic-version": "2026-10-21"}, json={
        "model": modelo(), "max_tokens": 16000,
        "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": esquema}},
        "messages": [{"role": "user", "content": [*map(_foto_anthropic, fotos), {"type": "text", "text": texto}]}]}).json()
    if r["stop_reason"] != "end_turn":
        raise Rechazo(f"Claude no ha terminado la respuesta ({r['stop_reason']})")
    return [b["text"] for b in r["content"] if b["type"] == "text"][-1]


def _openai(texto: str, fotos: list[bytes]) -> str:
    def pide(con: list[bytes]) -> str:
        partes = [{"type": "text", "text": texto}, *({"type": "image_url", "image_url": {
            "url": "data:image/jpeg;base64," + _b64(f)}} for f in con)]
        r = pedir_http("POST", f"{url()}/chat/completions", headers={"Authorization": f"Bearer {clave() or 'nada'}"}, json={
            "model": modelo(), "messages": [{"role": "user", "content": partes if con else texto}]}).json()
        return r["choices"][0]["message"]["content"]
    try:
        return pide(fotos)
    except (Rechazo, Espera) as e:
        # Hay modelos que no aceptan imágenes, y cada servicio lo dice con un código distinto
        if not fotos or not any(f"responde {n}" in str(e) for n in (400, 404, 415, 422, 500)):
            raise
        return pide([])


def _programa(m: Motor, texto: str, fotos: list[bytes]) -> str:
    """Un programa ya instalado y con sesión propia. Va sin herramientas y en una carpeta vacía: lo que dice un vídeo
    no puede hacer que toque nada. Tampoco recibe las claves de Poso."""
    entorno = {k: v for k, v in os.environ.items() if k not in config.PROPIAS and k != "CLAUDECODE"}
    with tempfile.TemporaryDirectory() as carpeta:
        rutas = []
        for i, f in enumerate(fotos):
            rutas.append(str(Path(carpeta) / f"{i}.jpg"))
            Path(rutas[-1]).write_bytes(f)
        elegido = ["--model", modelo()] if modelo() else []
        orden, entrada = [shutil.which(m.url) or m.url], texto
        if m.url == "claude":
            orden += ["-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--tools", "",
                      "--safe-mode", "--strict-mcp-config", "--no-session-persistence", *elegido]
            entrada = json.dumps({"type": "user", "message": {"role": "user", "content": [
                *map(_foto_anthropic, fotos), {"type": "text", "text": texto}]}}) + "\n"
        elif m.url == "codex":
            orden += ["exec", "--ephemeral", "--skip-git-repo-check", "--ignore-user-config", "--ignore-rules", "-s", "read-only",
                      "--disable", "shell_tool", *elegido, *(x for r in rutas for x in ("-i", r)), "-"]
        else:
            entorno["OPENCODE_CONFIG_CONTENT"] = json.dumps({"permission": {"*": "deny"}, "share": "disabled"})
            orden += ["run", "--pure", *elegido, *(x for r in rutas for x in ("-f", r))]
        try:
            r = subprocess.run(orden, input=entrada, capture_output=True, text=True, encoding="utf-8", cwd=carpeta, env=entorno, timeout=240)
        except subprocess.TimeoutExpired as e:
            raise Rechazo(f"{m.titulo} no contesta") from e
        except OSError as e:
            raise Espera(f"{m.titulo} no arranca: {e}") from e
    salida = r.stdout
    if m.url == "claude":
        fin = [json.loads(x) for x in salida.splitlines() if x.startswith("{") and '"type":"result"' in x]
        if not fin or fin[-1].get("is_error"):
            raise Espera(f"Claude Code: {(fin[-1].get('result') if fin else r.stderr) or 'sin respuesta'}"[:300])
        return fin[-1]["result"]
    if r.returncode:
        raise Espera(f"{m.titulo}: {(r.stderr or salida).strip()[-300:]}")
    return salida
