"""Ajustes: `.env` (claves) y `plantilla.toml` (cajas y acciones)."""
import os
import tomllib
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
if (RAIZ / ".env").is_file():
    for linea in (RAIZ / ".env").read_text(encoding="utf-8").splitlines():
        clave, igual, valor = linea.partition("=")
        if igual and not clave.lstrip().startswith("#"):
            os.environ.setdefault(clave.strip(), valor.strip().strip("\"'"))

DATOS = Path(os.environ.get("DATOS") or RAIZ / "datos")
GEMINI = os.environ.get("GEMINI_API_KEY", "")
MODELO = os.environ.get("MODELO") or "gemini-3.5-flash-lite"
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
