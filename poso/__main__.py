"""python -m poso                 arranca la web, los DMs y la cola
python -m poso ia              elegir la IA
python -m poso dm              recibir reels por DM de Instagram
python -m poso enlace NOMBRE   crea (o recupera) un buzón sin Instagram y da su enlace
python -m poso probar URL      analiza un vídeo y enseña la ficha, sin guardar nada
python -m poso comprobar       comprueba que la IA contesta"""
import json
import logging
import sys
import threading
import webbrowser

from . import asistente, cola, config, db, ia, motores, video, zernio


def main(args: list[str]) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    for ruidoso in ("httpx", "httpx2", "faster_whisper"):
        logging.getLogger(ruidoso).setLevel(logging.WARNING)
    if len(args) == 2 and args[0] == "enlace":
        with db.conectar() as con:
            u = db.usuario(con, "local:" + args[1].lower(), args[1])
            print(f"{config.URL}/b/{db.crear_llave(con, u['id'], 'buzon')}")
        return 0
    if len(args) == 2 and args[0] == "probar":
        r = video.reconocer(args[1])
        if not r or motores.problema():
            print(motores.problema() if r else "Enlace no admitido")
            return 1
        try:
            with video.Descarga(r[1]) as d:
                print(json.dumps(ia.ficha(d.ruta, d.descripcion, "", []), ensure_ascii=False, indent=2))
        except (video.NoSeBaja, ia.Espera, ia.Rechazo) as e:
            print(f"No ha salido: {e}")
            return 1
        return 0
    if args == ["comprobar"]:
        try:
            if falta := motores.problema():
                raise ia.Espera(falta)
            ia.ficha(None, "Truco de programación: si un dato se puede calcular a partir de otro, no lo guardes aparte.", "", [])
        except (ia.Espera, ia.Rechazo) as e:
            print(f"La IA no contesta bien: {e}\nPara cambiarla: {config.COMO} ia")
            return 1
        print("La IA contesta.")
        return 0
    if args in (["ia"], ["dm"]):
        try:
            bien = asistente.ia() if args == ["ia"] else asistente.dm()
        except (KeyboardInterrupt, EOFError):
            return 1
        if bien:
            print("Guardado.")
        return 0 if bien else 1
    if not args and not config.IA and sys.stdin.isatty():
        return asistente.otra_vez("ia") or asistente.otra_vez("abrir")
    abrir = args == ["abrir"]
    if args and not abrir:
        print(__doc__)
        return 1
    log = logging.getLogger("poso")
    falta = motores.problema()
    if not falta:
        threading.Thread(target=cola.bucle, daemon=True).start()
    else:
        log.warning("%s: los reels se guardan, pero no se analizan. Para elegir: %s ia", falta, config.COMO)
    if config.ZERNIO and config.CUENTA and config.PERMITIDOS:
        log.info("Leo los DMs de: %s", ", ".join(sorted(config.PERMITIDOS)))
        threading.Thread(target=zernio.bucle, daemon=True).start()
    else:
        log.info("DMs apagados: de momento, pega los enlaces. Para encenderlos: %s dm", config.COMO)
    import uvicorn
    log.info("Poso en %s", config.URL)
    if abrir:
        with db.conectar() as con:
            enlace = f"{config.URL}/b/{db.crear_llave(con, db.usuario(con, 'local:yo', 'yo')['id'], 'buzon')}"
        print(f"\nTu buzón: {enlace}\nPara pararlo: Ctrl+C\n", flush=True)
        threading.Timer(1.5, webbrowser.open, [enlace]).start()
    uvicorn.run("poso.web:app", host=config.ESCUCHA, port=config.PUERTO, access_log=False, log_level="warning")
    return 0


sys.exit(main(sys.argv[1:]))
