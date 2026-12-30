"""python -m poso                 arranca la web, los DMs y la cola
python -m poso enlace NOMBRE   crea (o recupera) un buzón sin Instagram y da su enlace
python -m poso probar URL      analiza un vídeo y enseña la ficha, sin guardar nada"""
import json
import logging
import sys
import threading

from . import cola, config, db, ia, video, zernio


def main(args: list[str]) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if len(args) == 2 and args[0] == "enlace":
        with db.conectar() as con:
            u = db.usuario(con, "local:" + args[1].lower(), args[1])
            print(f"{config.URL}/b/{db.crear_llave(con, u['id'], 'buzon')}")
        return 0
    if len(args) == 2 and args[0] == "probar":
        r = video.reconocer(args[1])
        if not r or not config.GEMINI:
            print("Falta GEMINI_API_KEY en .env" if r else "Enlace no admitido")
            return 1
        with video.Descarga(r[1]) as d:
            print(json.dumps(ia.ficha(d.ruta, d.descripcion, "", []), ensure_ascii=False, indent=2))
        return 0
    if args:
        print(__doc__)
        return 1
    log = logging.getLogger("poso")
    if config.GEMINI:
        threading.Thread(target=cola.bucle, daemon=True).start()
    else:
        log.warning("Sin GEMINI_API_KEY: los reels se guardan, pero no se analizan")
    if config.ZERNIO and config.CUENTA and config.PERMITIDOS:
        threading.Thread(target=zernio.bucle, daemon=True).start()
    else:
        log.warning("DMs apagados: hacen falta ZERNIO_API_KEY, ZERNIO_CUENTA y PERMITIDOS")
    import uvicorn
    log.info("Poso en %s", config.URL)
    uvicorn.run("poso.web:app", host="127.0.0.1", port=config.PUERTO, access_log=False, log_level="warning")
    return 0


sys.exit(main(sys.argv[1:]))
