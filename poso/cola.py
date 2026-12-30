"""La cola, de uno en uno: baja el vídeo, saca la ficha y lo borra. Y hace lo que se pide con los botones, que va primero."""
import json
import logging
import time

from . import config, db, ia, video

log = logging.getLogger("poso.cola")


def _ideas(con, uid: str) -> list[tuple[str, str]]:
    """Las últimas ideas distintas, para reconocer cuándo un reel repite una."""
    filas = con.execute("SELECT id, ficha FROM reel WHERE usuario=? AND ficha IS NOT NULL ORDER BY fecha DESC LIMIT 80", (uid,))
    return [(r["id"], f["idea"]) for r in filas if not (f := json.loads(r["ficha"]))["igual_que"]]


def procesar(con, r) -> None:
    ideas = _ideas(con, r["usuario"])
    datos = dict(visto=0)
    try:
        try:
            with video.Descarga(r["url"]) as d:
                desc = d.descripcion or r["descripcion"]
                f = ia.ficha(d.ruta, desc, r["dm"], ideas)
                d.portada(config.DATOS / "portadas" / f"{r['id']}.jpg")
                datos = dict(visto=1, autor=d.autor, duracion=d.duracion, descripcion=desc)
        except video.NoSeBaja as e:
            log.warning("%s: no se baja (%s)", r["id"], e)
            if r["intentos"] < 1 or not r["descripcion"].strip():
                raise
            f = ia.ficha(None, r["descripcion"], r["dm"], ideas)   # sin vídeo, con lo que llegó en el DM
        datos.update(ficha=json.dumps(f, ensure_ascii=False), estado="lista")
        log.info("%s: ficha lista", r["id"])
    except ia.Espera as e:
        log.warning("%s: %s. Se reintenta en 5 min", r["id"], e)
        datos = dict(espera=time.time() + 300)
    except (video.NoSeBaja, ia.Rechazo) as e:
        n = r["intentos"] + 1
        log.warning("%s: intento %d fallido (%s)", r["id"], n, e)
        datos = dict(intentos=n, espera=time.time() + 300 * n, estado="fallo" if n >= 3 else "cola")
    with con:
        con.execute(f"UPDATE reel SET {','.join(k + '=?' for k in datos)} WHERE id=?", (*datos.values(), r["id"]))
        borrado = not con.execute("SELECT 1 FROM reel WHERE id=?", (r["id"],)).fetchone()
    if borrado:   # la persona lo borró todo mientras se analizaba
        (config.DATOS / "portadas" / f"{r['id']}.jpg").unlink(missing_ok=True)


def encargo(con) -> bool:
    """Hace el siguiente encargo, si hay."""
    r = con.execute("SELECT e.*, r.ficha, r.descripcion, r.dm FROM encargo e JOIN reel r ON r.id=e.reel "
                    "WHERE e.estado='cola' AND e.espera<=? AND r.ficha IS NOT NULL ORDER BY e.espera, e.rowid LIMIT 1", (time.time(),)).fetchone()
    if not r:
        return False
    try:
        texto = ia.hacer(config.ACCIONES.get(r["accion"], r["accion"]), json.loads(r["ficha"]), r["descripcion"], r["dm"], r["extra"])
        datos = dict(texto=texto, estado="lista")
        log.info("%s: %s, hecho", r["reel"], r["accion"])
    except (ia.Espera, ia.Rechazo) as e:   # hay alguien esperando: se prueba tres veces seguidas y se dice
        n = r["intentos"] + 1
        log.warning("%s: %s, intento %d fallido (%s)", r["reel"], r["accion"], n, e)
        datos = dict(intentos=n, espera=time.time() + 10 * n, estado="fallo" if n >= 3 else "cola")
    with con:   # si lo ha vuelto a pedir con otra cosa entre medias, vale lo último
        con.execute(f"UPDATE encargo SET {','.join(k + '=?' for k in datos)} WHERE reel=? AND accion=? AND extra=?",
                    (*datos.values(), r["reel"], r["accion"], r["extra"]))
    return True


def bucle() -> None:
    db.limpiar_temporales()
    while True:
        try:
            with db.conectar() as con:
                if encargo(con):
                    continue
                r = con.execute("SELECT * FROM reel WHERE estado='cola' AND espera<=? ORDER BY fecha LIMIT 1",
                                (time.time(),)).fetchone()
                if r:
                    procesar(con, r)
        except Exception:
            log.exception("Incidencia en la cola")
            r = None
            time.sleep(30)
        time.sleep(1 if r else 2)
