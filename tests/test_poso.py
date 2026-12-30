import json
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.update(DATOS=tempfile.mkdtemp(), PERMITIDOS="ana", URL="http://testserver", GEMINI_API_KEY="x",
                  ZERNIO_API_KEY="x", ZERNIO_CUENTA="c1", LIMITE_MES="3", MODELO="m")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import httpx  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from poso import cola, config, db, ia, video, web, zernio  # noqa: E402

FICHA = dict(titulo="Arroz", idea="Reposa el arroz diez minutos.", caja="Recetas", puntos=["200 g de arroz"], tarea="Hacer arroz",
             gancho="", estructura="", imagen="", igual_que="")
ORIGEN = {"Origin": "http://testserver"}


def mensaje(i, url="https://www.instagram.com/reel/AAAAA{}/", texto="", cuando="2099-01-01T10:00:00.000Z"):
    # La forma es la de un reel real recibido por Zernio
    adj = [dict(url=url.format(i), type="video", originalType="ig_reel", payload=dict(url=url.format(i), title="Arroz fácil", reel_video_id="1"))] if url else []
    return dict(id=f"m{i}", message=texto, direction="incoming", createdAt=cuando, sentAt=cuando, attachments=adj, isDeleted=False)


@pytest.fixture
def mundo(monkeypatch):
    with db.conectar() as con:
        for t in ("usuario", "ajuste"):
            con.execute(f"DELETE FROM {t}")
        con.commit()
    m = dict(conv=dict(id="cv1", participantId="p1", participantUsername="ana"), mensajes=[], enviados=[], leidas=[], otras=[])

    def api(metodo, ruta, **k):
        if metodo == "POST":
            m["enviados"].append(k["json"]["message"])
            return {}
        if ruta == "/conversations":
            return dict(data=[m["conv"], *m["otras"]], pagination=dict(hasMore=False), sync=dict(nextUpdatedSince="2099-01-01T00:00:00Z"))
        m["leidas"].append(ruta)
        return dict(data=list(reversed(m["mensajes"])), pagination=dict(hasMore=False))
    monkeypatch.setattr(zernio, "_api", api)
    return m


def reels(con):
    return con.execute("SELECT * FROM reel ORDER BY rowid").fetchall()


def vuelta():
    with db.conectar() as con:
        zernio.vuelta(con)
        return reels(con)


def llave(tipo="buzon", uid="p1"):
    with db.conectar() as con:
        db.usuario(con, uid, uid)
        return db.crear_llave(con, uid, tipo)


def test_reconocer():
    assert video.reconocer("https://www.instagram.com/reel/DhiKVcXhxQ6/?igsh=1") == ("ig:DhiKVcXhxQ6", "https://www.instagram.com/reel/DhiKVcXhxQ6/")
    assert video.reconocer("https://youtu.be/abcdefghijk")[0] == "yt:abcdefghijk"
    for malo in ("https://evil.com/reel/DhiKVcXhxQ6/", "http://127.0.0.1/reel/abcdef", "https://instagram.com@evil.com/reel/abcdef/",
                 "https://instagram.com.evil.com/reel/abcdef/", "file:///etc/passwd", "https://www.instagram.com:99999/reel/abcdef/", ""):
        assert video.reconocer(malo) is None


def test_dm_guarda_una_vez_y_saluda_una_vez(mundo):
    mundo["mensajes"] = [mensaje(1), mensaje(2)]
    assert len(vuelta()) == 2 and len(vuelta()) == 2
    assert len(mundo["enviados"]) == 1 and "/b/" in mundo["enviados"][0]


def test_a_los_no_permitidos_ni_se_les_lee(mundo):
    mundo["conv"]["participantUsername"] = "otra"
    mundo["mensajes"] = [mensaje(1)]
    assert not vuelta() and not mundo["leidas"] and not mundo["enviados"]


def test_nota_enlace_y_limite(mundo):
    mundo["mensajes"] = [mensaje(1), mensaje(2, url="", texto="para el domingo"), mensaje(3, url="", texto="Enlace")]
    r = vuelta()
    assert r[0]["dm"] == "para el domingo" and r[0]["descripcion"] == "Arroz fácil"
    assert len(mundo["enviados"]) == 2
    mundo["mensajes"] += [mensaje(i) for i in range(4, 9)]
    assert len(vuelta()) == 3 and sum("Has llegado" in x for x in mundo["enviados"]) == 1


def test_si_falla_el_saludo_se_repite(mundo, monkeypatch):
    mundo["mensajes"] = [mensaje(1)]
    bien = zernio._api

    def mal(metodo, ruta, **k):
        if metodo == "POST":
            raise httpx.ConnectError("x")
        return bien(metodo, ruta, **k)
    monkeypatch.setattr(zernio, "_api", mal)
    with pytest.raises(httpx.ConnectError):
        vuelta()
    monkeypatch.setattr(zernio, "_api", bien)
    assert len(vuelta()) == 1 and len(mundo["enviados"]) == 1


class Falsa:
    def __init__(self, url):
        self.autor, self.descripcion, self.duracion, self.ruta = "chef", "Arroz", 20, Path("v.mp4")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def portada(self, destino):
        pass


def analiza():
    with db.conectar() as con:
        cola.procesar(con, reels(con)[-1])
        return reels(con)[-1]


def test_cola(mundo, monkeypatch):
    mundo["mensajes"] = [mensaje(1)]
    vuelta()
    monkeypatch.setattr(ia, "ficha", lambda ruta, *a: dict(FICHA, titulo="con" if ruta else "sin"))

    def no(url):
        raise video.NoSeBaja("privado")
    monkeypatch.setattr(video, "Descarga", no)
    assert analiza()["estado"] == "cola"
    r = analiza()   # a la segunda, con la descripción
    assert r["estado"] == "lista" and not r["visto"] and json.loads(r["ficha"])["titulo"] == "sin"
    monkeypatch.setattr(video, "Descarga", Falsa)
    assert analiza()["visto"] == 1

    def sin_cuota(*a):
        raise ia.Espera("429")
    monkeypatch.setattr(ia, "ficha", sin_cuota)
    antes = r["intentos"]
    r = analiza()
    assert r["intentos"] == antes and r["espera"] > time.time()


def test_gemini(monkeypatch, tmp_path):
    pedidos = []

    def pedir(metodo, url, **k):
        pedidos.append((metodo, url, k))
        if "/upload/" in url:
            return httpx.Response(200, headers={"x-goog-upload-url": "https://subida"})
        if url == "https://subida":
            return httpx.Response(200, json=dict(file=dict(name="files/1", uri="u", mimeType="video/mp4", state="ACTIVE")))
        if metodo == "DELETE":
            return httpx.Response(200, json={})
        return httpx.Response(200, json=dict(candidates=[dict(content=dict(parts=[dict(text=json.dumps(dict(FICHA, caja="Inventada", igual_que="zz")))]))]))
    monkeypatch.setattr(httpx, "request", lambda metodo, url, headers, timeout, **k: pedir(metodo, url, headers=headers, **k))
    v = tmp_path / "v.mp4"
    v.write_bytes(b"x")
    f = ia.ficha(v, "d", "n", [("aa", "otra")])
    assert f["caja"] in config.CAJAS and f["igual_que"] == ""
    assert pedidos[-1][0] == "DELETE"
    monkeypatch.setattr(httpx, "request", lambda *a, **k: httpx.Response(429, text="cuota"))
    with pytest.raises(ia.Espera):
        ia.ficha(None, "d", "n", [])


def test_web_y_mcp(mundo, monkeypatch):
    mundo["mensajes"] = [mensaje(1, texto="</script><b>")]
    vuelta()
    monkeypatch.setattr(ia, "ficha", lambda *a: FICHA)
    monkeypatch.setattr(video, "Descarga", Falsa)
    ident = analiza()["id"]
    c, otro = TestClient(web.app), TestClient(web.app)
    assert c.get("/").status_code == 401 and c.get("/api/datos").status_code == 401 and c.get("/b/mala").status_code == 401
    c.get("/b/" + llave())
    otro.get("/b/" + llave(uid="p2"))
    assert "</script><b>" not in c.get("/").text
    d = c.get("/api/datos").json()
    assert d["reels"][0]["idea"] == FICHA["idea"] and not otro.get("/api/datos").json()["reels"]
    e = dict(dec={ident: dict(c="aprender", amb="Recetas")}, hist=[ident], cola=[], ambs=["Recetas"], propios=[], producto="")
    assert c.post("/api/estado", json=dict(rev=0, estado=e)).status_code == 403
    assert c.post("/api/estado", json=dict(rev=0, estado=e), headers=ORIGEN).json() == dict(rev=1)
    assert c.post("/api/estado", json=dict(rev=0, estado=e), headers=ORIGEN).status_code == 409
    assert c.post("/api/anadir", json=dict(url="https://evil.com/x"), headers=ORIGEN).status_code == 400

    dir1 = c.post("/api/conector", headers=ORIGEN).json()["url"].removeprefix("http://testserver")
    ruta = c.post("/api/conector", headers=ORIGEN).json()["url"].removeprefix("http://testserver")
    pide = lambda r, m, **p: TestClient(web.app).post(r, json=dict(jsonrpc="2.0", id=1, method=m, params=p))  # noqa: E731
    assert pide(dir1, "ping").status_code == 404   # la anterior ya no vale
    assert pide("/mcp/" + llave(), "ping").status_code == 404   # la del buzón no sirve para la IA
    assert len(pide(ruta, "tools/list").json()["result"]["tools"]) == 2
    t = pide(ruta, "tools/call", name="buscar_guardado", arguments=dict(texto="ARROZ")).json()["result"]["content"][0]["text"]
    assert json.loads(t)[0]["caja"] == "Recetas"
    assert TestClient(web.app).post(ruta, json=dict(jsonrpc="2.0", method="notifications/initialized")).status_code == 202

    assert c.post("/api/borrar", headers=ORIGEN).status_code == 200
    assert c.get("/api/datos").status_code == 401 and pide(ruta, "ping").status_code == 404
    with db.conectar() as con:
        assert not con.execute("SELECT 1 FROM reel WHERE usuario='p1'").fetchone()
        assert not con.execute("SELECT 1 FROM mensaje WHERE usuario='p1'").fetchone()
    mundo["mensajes"] = [mensaje(1, cuando="2000-01-01T00:00:00.000Z"), mensaje(9)]   # lo de antes de borrar no vuelve
    with db.conectar() as con:
        db.ajuste(con, "inicio", "1999-01-01T00:00:00.000Z")
    assert [r["clave"] for r in vuelta()] == ["ig:AAAAA9"]
