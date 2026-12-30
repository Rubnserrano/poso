"""La web: un buzón por persona. Se entra con el enlace secreto que llega por DM."""
import html
import json
import re
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response

from . import config, db, mcp, motores, video

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
SEGURO = config.URL.startswith("https://")
COOKIE = "__Host-poso" if SEGURO else "poso"
WEB = config.RAIZ / "web"
CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
       "font-src https://fonts.gstatic.com; img-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'self'")


@app.middleware("http")
async def cabeceras(request: Request, seguir):
    r = await seguir(request)
    r.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
                      "X-Robots-Tag": "noindex", "Content-Security-Policy": CSP})
    r.headers.setdefault("Cache-Control", "no-store")
    return r


def quien(request: Request, con) -> str:
    uid = db.de_quien(con, request.cookies.get(COOKIE, ""), "buzon")
    if not uid:
        raise HTTPException(401, "sin sesión")
    return uid


async def cuerpo(request: Request, maximo: int = 1_000_000):
    crudo = b""
    async for trozo in request.stream():
        crudo += trozo
        if len(crudo) > maximo:
            raise HTTPException(413, "demasiado grande")
    try:
        d = json.loads(crudo)
    except ValueError:
        raise HTTPException(400, "no válido")
    if not isinstance(d, dict):
        raise HTTPException(400, "no válido")
    return d


def de_aqui(request: Request) -> None:
    o = urlsplit(request.headers.get("origin", "")).netloc
    if not o or o != request.headers.get("host"):
        raise HTTPException(403, "origen no válido")


def datos(con, uid: str) -> dict:
    u = con.execute("SELECT rev, estado FROM usuario WHERE id=?", (uid,)).fetchone()
    reels, hechos = [], {}
    for h in con.execute("SELECT e.* FROM encargo e JOIN reel r ON r.id=e.reel WHERE r.usuario=?", (uid,)):
        hechos.setdefault(h["reel"], {})[h["accion"]] = dict(estado=h["estado"], texto=h["texto"], extra=h["extra"])
    for r in con.execute("SELECT * FROM reel WHERE usuario=? ORDER BY fecha DESC, rowid DESC", (uid,)):
        f = json.loads(r["ficha"]) if r["ficha"] else {}
        desc = " ".join(r["descripcion"].split())
        corta = desc[:109] + "…" if len(desc) > 110 else desc
        idea = f.get("idea") or corta or "Aún sin analizar"
        reels.append(dict(
            id=r["id"], k=f.get("igual_que") or r["id"], t=f.get("titulo") or corta or "Reel nuevo", idea=idea,
            pend=r["estado"] == "cola", fallo=r["estado"] == "fallo", sinvideo=r["estado"] == "lista" and not r["visto"],
            tema="@" + r["autor"].lstrip("@") if r["autor"] else "", dur=f"{r['duracion'] // 60}:{r['duracion'] % 60:02d}" if r["duracion"] else "",
            dm=r["dm"], fecha=r["fecha"], url=r["url"], amb=f.get("caja") or "", h=f.get("tarea") or "Aplicar esto: " + idea,
            puntos=f.get("puntos") or [], hecho=hechos.get(r["id"], {}),
            forma=[f"{n}: {f[c]}" for n, c in (("Gancho", "gancho"), ("Estructura", "estructura"), ("Imagen", "imagen")) if f.get(c)],
            img=f"/portada/{r['id']}" if (config.DATOS / "portadas" / f"{r['id']}.jpg").is_file() else ""))
    return dict(reels=reels, rev=u["rev"], estado=json.loads(u["estado"]) if u["estado"] else None,
                cajas=list(config.CAJAS), acciones=config.ACCIONES, botones=config.BOTONES, ia=not motores.problema(), limite=config.LIMITE_MES, usados=db.usados(con, uid))


def _ia() -> str:
    m = motores.MOTORES.get(config.IA)
    return html.escape(urlsplit(config.URL_IA).hostname or "La IA" if config.URL_IA else m.titulo.split(",")[0] if m else "La IA")


def pagina(nombre: str, codigo: int = 200) -> HTMLResponse:
    return HTMLResponse((WEB / nombre).read_text(encoding="utf-8").replace("{{IA}}", _ia()), codigo)


@app.get("/")
def inicio(request: Request):
    with db.conectar() as con:
        try:
            d = datos(con, quien(request, con))
        except HTTPException:
            return pagina("entrar.html", 401)
    # Escapado: un texto de fuera no puede cerrar el <script>
    return _app("POSO", d)


def _app(nombre: str, d: dict) -> HTMLResponse:
    j = re.sub("[<>&\u2028\u2029]", lambda m: f"\\u{ord(m[0]):04x}", json.dumps(d, ensure_ascii=False))
    return HTMLResponse((WEB / "index.html").read_text(encoding="utf-8").replace("</head>", f"<script>window.{nombre}={j}</script></head>", 1))


@app.get("/demo")
def demo():
    return _app("PLANTILLA", dict(acciones=config.ACCIONES, botones=config.BOTONES))


@app.get("/privacidad")
def privacidad():
    return pagina("privacidad.html")


@app.get("/b/{llave}")
def entrar(llave: str):
    with db.conectar() as con:
        if not db.de_quien(con, llave, "buzon"):
            return pagina("entrar.html", 401)
    r = RedirectResponse("/", 303)
    r.set_cookie(COOKIE, llave, max_age=365 * 86400, path="/", secure=SEGURO, httponly=True, samesite="lax")
    return r


@app.get("/api/datos")
def leer(request: Request):
    with db.conectar() as con:
        return datos(con, quien(request, con))


def _valido(e) -> bool:
    return (isinstance(e, dict) and isinstance(e.get("dec"), dict) and all(isinstance(v, dict) for v in e["dec"].values())
            and all(isinstance(e.get(k), list) for k in ("cola", "hist", "ambs", "propios")) and isinstance(e.get("producto"), str))


@app.post("/api/estado")
async def guardar(request: Request):
    de_aqui(request)
    c = await cuerpo(request)
    if not isinstance(c.get("rev"), int) or not _valido(c.get("estado")):
        raise HTTPException(400, "no válido")
    with db.conectar() as con:
        uid = quien(request, con)
        with con:   # solo si nadie ha guardado desde otro aparato entre medias
            n = con.execute("UPDATE usuario SET rev=rev+1, estado=? WHERE id=? AND rev=?",
                            (json.dumps(c["estado"], ensure_ascii=False), uid, c["rev"])).rowcount
        if n:
            return dict(rev=c["rev"] + 1)
        d = datos(con, uid)
    return JSONResponse(dict(rev=d["rev"], estado=d["estado"]), 409)


@app.post("/api/anadir")
async def anadir(request: Request):
    de_aqui(request)
    c = await cuerpo(request, 5000)
    r = video.reconocer(str(c.get("url") or ""))
    if not r:
        raise HTTPException(400, "Ese enlace no vale. Pega el de un reel de Instagram, un TikTok o un Short.")
    with db.conectar() as con:
        n = db.anadir(con, quien(request, con), *r, dm=" ".join(str(c.get("dm") or "").split()))
    if n != "nuevo":
        raise HTTPException(409, "Ese ya lo tienes." if n == "repetido" else f"Has llegado a los {config.LIMITE_MES} reels de este mes.")
    return dict(ok=True)


@app.post("/api/nota")
async def nota(request: Request):
    de_aqui(request)
    c = await cuerpo(request, 5000)
    dm = " ".join(str(c.get("dm") or "").split())[:300]
    with db.conectar() as con:
        if not db.anotar(con, quien(request, con), str(c.get("id") or ""), dm):
            raise HTTPException(404, "no existe")
    return dict(dm=dm)


@app.post("/api/hacer")
async def hacer(request: Request):
    de_aqui(request)
    c = await cuerpo(request, 5000)
    accion = str(c.get("accion") or "")
    if accion not in config.ACCIONES:
        raise HTTPException(400, "Ese botón ya no está en la plantilla.")
    if falta := motores.problema():
        raise HTTPException(409, falta)
    with db.conectar() as con:
        n = db.encargar(con, quien(request, con), str(c.get("id") or ""), accion, " ".join(str(c.get("extra") or "").split()))
    if n != "ok":
        raise HTTPException(409, "Este reel no se ha podido analizar." if n == "no" else "Has llegado al límite de encargos de este mes.")
    return dict(ok=True)


@app.post("/api/conector")
def conector(request: Request):
    de_aqui(request)
    with db.conectar() as con:
        return dict(url=f"{config.URL}/mcp/{db.crear_llave(con, quien(request, con), 'ia')}")


@app.post("/api/borrar")
def borrar(request: Request):
    de_aqui(request)
    with db.conectar() as con:
        db.borrar_todo(con, quien(request, con))
    r = JSONResponse(dict(ok=True))
    r.delete_cookie(COOKIE, path="/", secure=SEGURO, httponly=True, samesite="lax")
    return r


@app.get("/portada/{ident}")
def portada(ident: str, request: Request):
    with db.conectar() as con:
        f = con.execute("SELECT id FROM reel WHERE id=? AND usuario=?", (ident, quien(request, con))).fetchone()
    ruta = config.DATOS / "portadas" / f"{f['id']}.jpg" if f else None
    if not ruta or not ruta.is_file():
        raise HTTPException(404, "no existe")
    return FileResponse(ruta, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


@app.post("/mcp/{llave}")
async def conectar_ia(llave: str, request: Request):
    m = await cuerpo(request, 100_000)
    with db.conectar() as con:
        uid = db.de_quien(con, llave, "ia")
        if not uid:
            raise HTTPException(404, "no existe")
        r = mcp.responder(con, uid, m)
    return JSONResponse(r) if r else Response(status_code=202)
