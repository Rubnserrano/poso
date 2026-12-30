"""La base (SQLite). De cada reel se guarda la ficha (con lo que se dice), el enlace y una miniatura; el vídeo no."""
import hashlib
import json
import secrets
import shutil
import sqlite3
import threading
from contextlib import closing
from datetime import datetime, timezone

from . import config

ESQUEMA = """
CREATE TABLE IF NOT EXISTS usuario(id TEXT PRIMARY KEY, nombre TEXT NOT NULL, saludado INTEGER NOT NULL DEFAULT 0,
  aviso_limite TEXT NOT NULL DEFAULT '', rev INTEGER NOT NULL DEFAULT 0, estado TEXT);
CREATE TABLE IF NOT EXISTS llave(hash TEXT PRIMARY KEY, usuario TEXT NOT NULL REFERENCES usuario(id) ON DELETE CASCADE,
  tipo TEXT NOT NULL, creada TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reel(id TEXT PRIMARY KEY, usuario TEXT NOT NULL REFERENCES usuario(id) ON DELETE CASCADE,
  clave TEXT NOT NULL, url TEXT NOT NULL, dm TEXT NOT NULL DEFAULT '', descripcion TEXT NOT NULL DEFAULT '',
  autor TEXT NOT NULL DEFAULT '', duracion INTEGER NOT NULL DEFAULT 0, fecha TEXT NOT NULL,
  estado TEXT NOT NULL DEFAULT 'cola', intentos INTEGER NOT NULL DEFAULT 0, espera REAL NOT NULL DEFAULT 0,
  visto INTEGER NOT NULL DEFAULT 0, ficha TEXT, UNIQUE(usuario, clave));
CREATE TABLE IF NOT EXISTS encargo(reel TEXT NOT NULL REFERENCES reel(id) ON DELETE CASCADE, accion TEXT NOT NULL,
  extra TEXT NOT NULL DEFAULT '', estado TEXT NOT NULL DEFAULT 'cola', intentos INTEGER NOT NULL DEFAULT 0,
  espera REAL NOT NULL DEFAULT 0, texto TEXT NOT NULL DEFAULT '', PRIMARY KEY(reel, accion));
CREATE TABLE IF NOT EXISTS mensaje(id TEXT PRIMARY KEY, usuario TEXT NOT NULL REFERENCES usuario(id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS ajuste(clave TEXT PRIMARY KEY, valor TEXT NOT NULL);
"""


_cerrojo, _lista = threading.Lock(), False


def conectar():
    global _lista
    config.DATOS.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(config.DATOS / "poso.sqlite3", timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    with _cerrojo:   # una vez y de uno en uno: cambiar a WAL con otra conexión abierta falla sin esperar
        if not _lista:
            con.execute("PRAGMA journal_mode=WAL")
            con.executescript(ESQUEMA)
            _lista = True
    return closing(con)


def ahora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ajuste(con, clave: str, valor: str | None = None) -> str:
    if valor is not None:
        with con:
            con.execute("INSERT OR REPLACE INTO ajuste VALUES(?,?)", (clave, valor))
        return valor
    f = con.execute("SELECT valor FROM ajuste WHERE clave=?", (clave,)).fetchone()
    return f[0] if f else ""


def usuario(con, ident: str, nombre: str) -> sqlite3.Row:
    with con:
        con.execute("INSERT INTO usuario(id,nombre) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET nombre=excluded.nombre",
                    (ident, nombre))
    return con.execute("SELECT * FROM usuario WHERE id=?", (ident,)).fetchone()


# ── Llaves: el enlace al buzón («buzon») y el de conectar una IA («ia»). Solo se guarda su huella ──

def _huella(llave: str) -> str:
    return hashlib.sha256(llave.encode()).hexdigest()


def crear_llave(con, uid: str, tipo: str) -> str:
    llave = secrets.token_urlsafe(32)
    with con:
        if tipo == "ia":   # una sola: crear otra desconecta la anterior
            con.execute("DELETE FROM llave WHERE usuario=? AND tipo='ia'", (uid,))
        con.execute("INSERT INTO llave VALUES(?,?,?,?)", (_huella(llave), uid, tipo, ahora()))
    return llave


def de_quien(con, llave: str, tipo: str) -> str:
    f = con.execute("SELECT usuario FROM llave WHERE hash=? AND tipo=?", (_huella(llave or ""), tipo)).fetchone()
    return f[0] if f else ""


# ── Reels ──

def usados(con, uid: str) -> int:
    return con.execute("SELECT COUNT(*) FROM reel WHERE usuario=? AND substr(fecha,1,7)=? AND estado<>'fallo'",
                       (uid, ahora()[:7])).fetchone()[0]


def anadir(con, uid: str, clave: str, url: str, dm: str = "", descripcion: str = "") -> str:
    """«nuevo», «repetido» o «limite»."""
    if con.execute("SELECT 1 FROM reel WHERE usuario=? AND clave=?", (uid, clave)).fetchone():
        return "repetido"
    if usados(con, uid) >= config.LIMITE_MES:
        return "limite"
    with con:
        con.execute("INSERT INTO reel(id,usuario,clave,url,dm,descripcion,fecha) VALUES(?,?,?,?,?,?,?)",
                    (secrets.token_hex(8), uid, clave, url, dm[:300], descripcion[:3000], ahora()))
    return "nuevo"


def anotar(con, uid: str, ident: str, dm: str) -> bool:
    with con:
        return con.execute("UPDATE reel SET dm=? WHERE id=? AND usuario=?", (dm[:300], ident, uid)).rowcount == 1


def encargar(con, uid: str, ident: str, accion: str, extra: str) -> str:
    """Pide que la IA haga algo con un reel: «ok», «no» si no se puede o «limite». Repetirlo lo rehace."""
    if not con.execute("SELECT 1 FROM reel WHERE id=? AND usuario=? AND estado<>'fallo'", (ident, uid)).fetchone():
        return "no"
    mes = f"encargos:{_huella(uid)}:{ahora()[:7]}"
    van = int(ajuste(con, mes) or 0)
    if van >= config.LIMITE_MES * 5:
        return "limite"
    ajuste(con, mes, str(van + 1))
    with con:
        con.execute("INSERT INTO encargo(reel,accion,extra) VALUES(?,?,?) ON CONFLICT(reel,accion) DO UPDATE SET "
                    "extra=excluded.extra, estado='cola', intentos=0, espera=0", (ident, accion, extra[:300]))
    return "ok"


def _marca(uid: str) -> str:
    return "borrado:" + _huella(uid)


def borrado(con, uid: str) -> str:
    """Cuándo lo borró todo, para no volver a traer lo anterior del chat de Instagram."""
    return ajuste(con, _marca(uid))


def borrar_todo(con, uid: str) -> None:
    ajuste(con, _marca(uid), ahora())
    for r in con.execute("SELECT id FROM reel WHERE usuario=?", (uid,)).fetchall():
        (config.DATOS / "portadas" / f"{r['id']}.jpg").unlink(missing_ok=True)
    with con:
        con.execute("DELETE FROM usuario WHERE id=?", (uid,))


def guardado(con, uid: str) -> list[dict]:
    """Lo que la persona ha decidido quedarse, con su caja: es lo único que ve su IA."""
    f = con.execute("SELECT estado FROM usuario WHERE id=?", (uid,)).fetchone()
    dec = json.loads(f["estado"])["dec"] if f and f["estado"] else {}
    return [dict(id=r["id"], url=r["url"], dm=r["dm"], fecha=r["fecha"][:10], ficha=json.loads(r["ficha"]),
                 caja=dec[r["id"]].get("amb") or "Hacer")
            for r in con.execute("SELECT * FROM reel WHERE usuario=? AND ficha IS NOT NULL ORDER BY fecha DESC", (uid,))
            if dec.get(r["id"], {}).get("c") in ("aprender", "hacer")]


def limpiar_temporales() -> None:
    shutil.rmtree(config.DATOS / "tmp", ignore_errors=True)
