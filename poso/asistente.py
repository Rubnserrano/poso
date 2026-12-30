"""Las preguntas del primer arranque. Lo que contestas se guarda en `.env`."""
import getpass
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys

import httpx

from . import config
from .motores import MOTORES

ENV = config.RAIZ / ".env"


def guardar(**valores: str) -> None:
    """Cambia o añade líneas de .env sin tocar el resto."""
    lineas = ENV.read_text(encoding="utf-8").splitlines() if ENV.is_file() else []
    for k, v in valores.items():
        v = " ".join(v.split())
        n = next((i for i, x in enumerate(lineas) if x.partition("=")[0].strip() == k), None)
        if n is None:
            lineas.append(f"{k}={v}")
        else:
            lineas[n] = f"{k}={v}"
    ENV.touch(mode=0o600)
    ENV.chmod(0o600)
    ENV.write_text("\n".join(lineas) + "\n", encoding="utf-8")


def otra_vez(*orden: str) -> int:
    """Arranca de nuevo con el .env recién escrito."""
    entorno = {k: v for k, v in os.environ.items() if k not in config.DEL_ARCHIVO}
    try:
        return subprocess.call([sys.executable, "-m", "poso", *orden], env=entorno, cwd=config.RAIZ)
    except KeyboardInterrupt:
        return 0


def _elige(pregunta: str, opciones: list[str]) -> int:
    for i, o in enumerate(opciones, 1):
        print(f"  {i}. {o}")
    while True:
        r = input(f"{pregunta} [1]: ").strip() or "1"
        if r.isdigit() and 1 <= int(r) <= len(opciones):
            return int(r) - 1


def _obligatorio(pregunta: str, oculto: bool = False) -> str:
    while True:
        if r := (getpass.getpass if oculto else input)(pregunta).strip():
            return r


def ia() -> bool:
    print("\n¿Con qué IA?")
    instalados = [n for n, m in MOTORES.items() if m.tipo == "programa" and shutil.which(m.url)]
    cortos = [*instalados, "gemini"]
    notas = {"gemini": " (con clave; ve el vídeo entero)"} | {n: " (ya lo tienes: sin clave)" for n in instalados}
    n = _elige("Número", [*(MOTORES[x].titulo + notas[x] for x in cortos), "Otras…"])
    if n == len(cortos):
        cortos = [x for x, m in MOTORES.items() if m.tipo != "programa" and x != "gemini"]
        n = _elige("Número", [MOTORES[x].titulo for x in cortos])
    nombre = cortos[n]
    m, v = MOTORES[nombre], dict(IA=nombre, IA_CLAVE="", IA_MODELO="", IA_URL="")
    if m.tipo != "programa":
        if not m.url:
            v["IA_URL"] = _obligatorio("Dirección (acaba en /v1): ")
        if m.variable and os.environ.get(m.variable):
            print(f"Uso la clave que ya tienes en {m.variable}.")
        elif m.variable:
            v["IA_CLAVE"] = _obligatorio(f"Pega la clave ({m.donde}). No se verá al escribir: ", oculto=True)
        elif nombre == "otra":
            v["IA_CLAVE"] = getpass.getpass("Clave (vacío si no hace falta): ").strip()
        if not m.modelo:
            v["IA_MODELO"] = _obligatorio("Modelo, mejor si entiende imágenes: ")
    guardar(**v)
    if m.tipo != "gemini" and not all(importlib.util.find_spec(x) for x in ("av", "PIL", "faster_whisper")):
        print("Instalando lo necesario para escuchar los vídeos…")
        if subprocess.call([sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r",
                            str(config.RAIZ / "requirements-otras.txt")]):
            return False
    print("Probando la IA…")
    return otra_vez("comprobar") == 0


def _tailscale() -> str:
    """La dirección de este ordenador en Tailscale, si lo tiene: se abre desde el móvil sin publicar nada."""
    try:
        r = subprocess.run(["tailscale", "status", "--json"], capture_output=True, text=True, timeout=10)
        nombre = json.loads(r.stdout)["Self"]["DNSName"].rstrip(".")
        return f"https://{nombre}:{config.PUERTO}" if nombre else ""
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
        return ""


def _usuarios() -> str:
    while True:
        r = _obligatorio("¿Quién puede mandar reels? Tu usuario de Instagram, o varios separados por comas (* = cualquiera): ")
        nombres = [n.strip().lstrip("@").lower() for n in r.split(",") if n.strip()]
        malos = [n for n in nombres if n != "*" and not re.fullmatch(r"[a-z0-9._]{1,30}", n)]
        if malos or not nombres:
            print(f"Esto no es un usuario de Instagram: {', '.join(malos) or r}")
        elif input(f"Solo atenderé a {', '.join('@' + n for n in nombres) if '*' not in nombres else 'cualquiera'}. "
                   "¿Está bien escrito? [S/n]: ").strip().lower() in ("", "s", "si", "sí"):
            return ",".join(nombres)


def _direccion() -> str:
    """Un servidor ya la tiene puesta. En un ordenador, la de Tailscale; si no hay, solo se abre aquí."""
    if config.URL.startswith("https://"):
        return config.URL
    if url := _tailscale():
        print(f"\nPara abrir tu buzón desde el móvil he encontrado tu Tailscale: {url}\nActívalo una vez, en otra terminal:\n"
              f"  sudo tailscale serve --bg --https={config.PUERTO} http://127.0.0.1:{config.PUERTO}")
        return url
    print(f"\nEl buzón se abrirá solo en este ordenador ({config.URL}).\nPara verlo en el móvil, instala Tailscale en los dos "
          "(https://tailscale.com/download) y repite este paso.")
    return config.URL


def dm() -> bool:
    print("\nHace falta una cuenta profesional de Instagram conectada a https://zernio.com")
    clave = _obligatorio("Clave de Zernio. No se verá al escribir: ", oculto=True)
    try:
        r = httpx.get("https://api.zernio.com/v2/accounts", params={"platform": "instagram"},
                      headers={"Authorization": f"Bearer {clave}"}, timeout=30)
        r.raise_for_status()
        cuentas = r.json()["data"]
    except (httpx.HTTPError, KeyError, ValueError) as e:
        print(f"Zernio no acepta la clave o no responde ({getattr(getattr(e, 'response', None), 'status_code', type(e).__name__)})")
        return False
    if not cuentas:
        print("Esa clave no tiene ninguna cuenta de Instagram conectada")
        return False
    print("¿Qué cuenta recibe los reels?")
    cuenta = cuentas[_elige("Número", ["@" + str(c["username"]).lstrip("@") for c in cuentas])]
    quien = _usuarios()
    url = _direccion()
    guardar(ZERNIO_API_KEY=clave, ZERNIO_CUENTA=cuenta["id"], PERMITIDOS=quien, URL=url)
    print(f"\nListo. Arranca Poso y manda un reel por DM a @{str(cuenta['username']).lstrip('@')}.")
    return True
