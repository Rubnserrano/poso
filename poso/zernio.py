"""Recoge los DMs de la cuenta de Instagram de Poso, a través de Zernio (API oficial de Meta).

Solo se abren las conversaciones de quien está en PERMITIDOS. No hace falta una dirección pública: se pregunta cada poco."""
import hashlib
import logging
import re
import time
from datetime import datetime, timedelta, timezone

import httpx

from . import config, db, video

log = logging.getLogger("poso.dm")
API = "https://api.zernio.com/v2"
CADA = 15
SALUDO = ("Guardado. Este es tu buzón, solo tuyo: {enlace}\n\nSigue mandándome reels y te los dejo ahí. "
          "Si pierdes el enlace, escríbeme «enlace». Qué guardo y cómo borrarlo: {url}/privacidad")


def _api(metodo: str, ruta: str, **k) -> dict:
    r = httpx.request(metodo, API + ruta, timeout=30,
                      headers={"Authorization": f"Bearer {config.ZERNIO}", **k.pop("headers", {})}, **k)
    r.raise_for_status()
    return r.json()


def contestar(conversacion: str, texto: str, motivo: str) -> None:
    llave = hashlib.sha256(f"{conversacion}:{motivo}".encode()).hexdigest()
    _api("POST", "/messages", json={"conversationId": conversacion, "message": texto}, headers={"Idempotency-Key": llave})


def permitido(nombre: str) -> bool:
    return "*" in config.PERMITIDOS or (nombre or "").lower() in config.PERMITIDOS


def reels_de(m: dict) -> list[tuple[str, str, str]]:
    """(clave, enlace, descripción) de cada reel de un mensaje: compartido o escrito como enlace."""
    salida = []
    for a in m.get("attachments") or []:
        p = a.get("payload") or {}
        if r := video.reconocer(str(p.get("url") or a.get("url") or "")):
            salida.append((*r, str(p.get("title") or "")))
    return salida + [(*r, "") for r in video.enlaces(m.get("message") or "")]


def atender(con, conv: dict, m: dict) -> None:
    u = db.usuario(con, conv["participantId"], conv["participantUsername"])
    if con.execute("SELECT 1 FROM mensaje WHERE id=?", (m["id"],)).fetchone():
        return
    texto = video.sin_enlaces(m.get("message") or "")
    encontrados = reels_de(m)
    resultados = [db.anadir(con, u["id"], clave, url, texto, desc) for clave, url, desc in encontrados]
    if not encontrados and texto:
        if re.fullmatch(r"(mi |el )?enlace\W*", texto, re.I):
            contestar(conv["id"], f"Tu buzón: {config.URL}/b/{db.crear_llave(con, u['id'], 'buzon')}", m["id"])
        else:   # lo escrito justo después de un reel es su nota
            with con:
                con.execute("UPDATE reel SET dm=substr(trim(dm||' '||?),1,300) WHERE id=(SELECT id FROM reel WHERE usuario=? "
                            "AND fecha>=? ORDER BY fecha DESC, rowid DESC LIMIT 1)",
                            (texto, u["id"], (datetime.now(timezone.utc) - timedelta(minutes=3)).isoformat(timespec="seconds")))
    elif encontrados and not u["saludado"]:
        enlace = f"{config.URL}/b/{db.crear_llave(con, u['id'], 'buzon')}"
        contestar(conv["id"], SALUDO.format(enlace=enlace, url=config.URL), m["id"])
        with con:
            con.execute("UPDATE usuario SET saludado=1 WHERE id=?", (u["id"],))
    mes = db.ahora()[:7]
    if "limite" in resultados and u["aviso_limite"] != mes:
        contestar(conv["id"], f"Has llegado a los {config.LIMITE_MES} reels de este mes. El día 1 vuelves a tener sitio.", "limite" + mes)
        with con:
            con.execute("UPDATE usuario SET aviso_limite=? WHERE id=?", (mes, u["id"]))
    with con:
        con.execute("INSERT INTO mensaje VALUES(?,?)", (m["id"], u["id"]))
    if encontrados:
        log.info("%d reel(s) de un DM: %s", len(encontrados), ", ".join(resultados))


def vuelta(con) -> None:
    inicio = db.ajuste(con, "inicio") or db.ajuste(con, "inicio", (
        datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S.000Z"))
    desde = db.ajuste(con, "desde") or inicio
    cursor, siguiente = None, ""
    while True:
        filtro = {"accountId": config.CUENTA, "platform": "instagram", "updatedSince": desde, "limit": 50}
        pagina = _api("GET", "/conversations", params={**filtro, **({"cursor": cursor} if cursor else {})})
        for conv in pagina["data"]:
            if permitido(conv.get("participantUsername")):
                _conversacion(con, conv, inicio)
        siguiente = (pagina.get("sync") or {}).get("nextUpdatedSince") or siguiente
        p = pagina.get("pagination") or {}
        cursor = p.get("nextCursor")
        if not p.get("hasMore") or not cursor:
            break
    if siguiente:   # solo si toda la vuelta ha ido bien; lo repetido se descarta por el id del mensaje
        db.ajuste(con, "desde", siguiente)


def _conversacion(con, conv: dict, inicio: str) -> None:
    nuevos, cursor = [], None
    inicio = max(inicio, db.borrado(con, conv["participantId"]))
    for _ in range(10):
        params = {"sort": "sent-desc", "limit": 50, "view": "full", **({"cursor": cursor} if cursor else {})}
        pagina = _api("GET", f"/conversations/{conv['id']}/messages", params=params)
        for m in pagina["data"]:
            if str(m.get("sentAt") or m["createdAt"]) < inicio or con.execute(
                    "SELECT 1 FROM mensaje WHERE id=?", (m["id"],)).fetchone():
                cursor = None
                break
            if m.get("direction") == "incoming" and not m.get("isDeleted"):
                nuevos.append(m)
        else:
            cursor = (pagina.get("pagination") or {}).get("nextCursor")
        if not cursor:
            break
    for m in reversed(nuevos):
        atender(con, conv, m)


def bucle() -> None:
    while True:
        espera = CADA
        try:
            with db.conectar() as con:
                vuelta(con)
        except httpx.HTTPStatusError as e:
            espera = 120
            log.warning("Zernio responde %s: %s", e.response.status_code, e.response.text[:200])
        except httpx.HTTPError as e:
            espera = 60
            log.warning("Zernio no responde: %s", type(e).__name__)
        except Exception:
            espera = 60
            log.exception("Incidencia al leer los DMs")
        time.sleep(espera)
