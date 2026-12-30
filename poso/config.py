"""Ajustes: `.env` o variables del sistema, que mandan sobre él, y `plantilla.toml` (cajas y acciones)."""
import os
import tomllib
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PROPIAS = {"IA_CLAVE", "ZERNIO_API_KEY"}   # no se pasan a ningún otro programa
DEL_ARCHIVO: set[str] = set()
if (RAIZ / ".env").is_file():
    for linea in (RAIZ / ".env").read_text(encoding="utf-8").splitlines():
        clave, igual, valor = linea.partition("=")
        if igual and not clave.lstrip().startswith("#"):
            if clave.strip() not in os.environ:
                DEL_ARCHIVO.add(clave.strip())
                os.environ[clave.strip()] = valor.strip().strip("\"'")

DATOS = Path(os.environ.get("DATOS") or RAIZ / "datos")
IA = os.environ.get("IA", "").strip().lower()
CLAVE = os.environ.get("IA_CLAVE", "")
MODELO = os.environ.get("IA_MODELO", "")
URL_IA = os.environ.get("IA_URL", "")
ESCUCHA = os.environ.get("ESCUCHA") or "127.0.0.1"
COMO = os.environ.get("COMO") or "python3 empezar.py"   # el comando que ve la gente en los avisos
WHISPER = os.environ.get("WHISPER") or "small"
ZERNIO = os.environ.get("ZERNIO_API_KEY", "")
CUENTA = os.environ.get("ZERNIO_CUENTA", "")
PERMITIDOS = {p.strip().lstrip("@").lower() for p in os.environ.get("PERMITIDOS", "").split(",") if p.strip()}
PUERTO = int(os.environ.get("PUERTO") or 8472)
URL = (os.environ.get("URL") or f"http://localhost:{PUERTO}").rstrip("/")
LIMITE_MES = int(os.environ.get("LIMITE_MES") or 30)
MAX_SEGUNDOS, MAX_BYTES = 600, 100 * 1024**2

_p = tomllib.loads((RAIZ / "plantilla.toml").read_text(encoding="utf-8"))
IDIOMA = _p.get("idioma", "español")
CAJAS: dict[str, str] = _p["cajas"]
ACCIONES: dict[str, str] = _p.get("acciones", {})
BOTONES: dict[str, list[str]] = {c: [a for a in l if a in ACCIONES] for c, l in _p.get("botones", {}).items()}
