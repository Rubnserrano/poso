#!/usr/bin/env python3
"""Instala Poso en esta carpeta y lo arranca. Solo hace falta Python 3.11 o posterior.

python3 empezar.py              arranca (la primera vez pregunta qué IA usar)
python3 empezar.py ia           cambiar de IA
python3 empezar.py dm           recibir reels por DM de Instagram
python3 empezar.py enlace yo    tu enlace al buzón
python3 empezar.py probar URL   analizar un vídeo sin guardarlo"""
import os
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
VENV = RAIZ / ".venv"
PY = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def main() -> int:
    if sys.version_info < (3, 11):
        print("Hace falta Python 3.11 o posterior")
        return 1
    if not PY.is_file():
        print("Preparando Poso (solo la primera vez)…")
        if subprocess.call([sys.executable, "-m", "venv", str(VENV)]):
            print("No se ha podido crear .venv. En Debian y Ubuntu: sudo apt install python3-venv")
            return 1
    pide, puesto = (RAIZ / "requirements.txt").read_text(), VENV / "instalado.txt"
    if not puesto.is_file() or puesto.read_text() != pide:
        if subprocess.call([str(PY), "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", str(RAIZ / "requirements.txt")]):
            return 1
        puesto.write_text(pide)
    try:
        return subprocess.call([str(PY), "-m", "poso", *sys.argv[1:]], cwd=RAIZ)
    except KeyboardInterrupt:
        return 0


sys.exit(main())
