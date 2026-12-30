import json
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.update(DATOS=tempfile.mkdtemp(), PERMITIDOS="ana", URL="http://testserver", IA="gemini", IA_CLAVE="x",
                  ZERNIO_API_KEY="x", ZERNIO_CUENTA="c1", LIMITE_MES="3", IA_MODELO="m")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import httpx  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from poso import asistente, cola, config, db, ia, material, motores, video, web, zernio  # noqa: E402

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
        # Zernio da un 400 con cualquier campo que no conoce
        assert set(k.get("params", {})) <= {"accountId", "platform", "updatedSince", "limit", "cursor", "sort"}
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
        return httpx.Response(200, json=dict(candidates=[dict(content=dict(parts=[dict(text=json.dumps(dict(FICHA, caja="Inventada", igual_que="zz", voz="hola  a todos")))]))]))
    monkeypatch.setattr(httpx, "request", lambda metodo, url, headers, timeout, **k: pedir(metodo, url, headers=headers, **k))
    v = tmp_path / "v.mp4"
    v.write_bytes(b"x")
    f = ia.ficha(v, "d", "n", [("aa", "otra")])
    assert f["caja"] in config.CAJAS and f["igual_que"] == "" and f["voz"] == "hola a todos"
    assert pedidos[-1][0] == "DELETE"
    for mala in (httpx.Response(429, text="cuota"), httpx.Response(400, json=dict(error=dict(message="API key not valid.")))):
        monkeypatch.setattr(httpx, "request", lambda *a, r=mala, **k: r)
        with pytest.raises(ia.Espera):
            ia.ficha(None, "d", "n", [])


def test_web_y_mcp(mundo, monkeypatch):
    mundo["mensajes"] = [mensaje(1, texto="</script><b>")]
    vuelta()
    monkeypatch.setattr(ia, "ficha", lambda *a: dict(FICHA, gancho="Empieza por el final", voz="déjalo tapado"))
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
    assert len(pide(ruta, "tools/list").json()["result"]["tools"]) == 3
    t = pide(ruta, "tools/call", name="buscar_guardado", arguments=dict(texto="ARROZ")).json()["result"]["content"][0]["text"]
    r = json.loads(t)
    assert r["total"] == 1 and r["reels"][0]["caja"] == "Recetas" and r["reels"][0]["gancho"] == "Empieza por el final"
    usa = lambda n, **a: json.loads(pide(ruta, "tools/call", name=n, arguments=a).json()["result"]["content"][0]["text"])  # noqa: E731
    hoy = db.ahora()[:10]
    assert usa("buscar_guardado", desde=hoy, hasta=hoy)["total"] == 1 and usa("buscar_guardado", hasta="2020-01-01")["total"] == 0
    assert usa("buscar_guardado", texto="tapado")["total"] == 1   # solo sale en lo que se dice
    assert usa("leer_transcripcion", id=ident)["transcripcion"] == "déjalo tapado" and "error" in usa("leer_transcripcion", id="otro")

    nota = dict(id=ident, dm=" para  el domingo ")
    assert c.post("/api/nota", json=nota).status_code == 403
    assert otro.post("/api/nota", json=nota, headers=ORIGEN).status_code == 404   # la de otra persona no se toca
    assert c.post("/api/nota", json=nota, headers=ORIGEN).json() == dict(dm="para el domingo")
    assert usa("buscar_guardado")["reels"][0]["nota"] == c.get("/api/datos").json()["reels"][0]["dm"] == "para el domingo"
    assert "voz" not in json.dumps(c.get("/api/datos").json())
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


def motor(monkeypatch, nombre, modelo="m"):
    monkeypatch.setattr(config, "IA", nombre)
    monkeypatch.setattr(config, "MODELO", modelo)
    monkeypatch.setattr(material, "de", lambda ruta: ([b"foto"], "hola"))


def test_claude_y_compatibles(monkeypatch):
    pedidos, respuestas = [], []

    def pide(metodo, url, headers, timeout, json):
        pedidos.append((url, headers, json))
        return respuestas.pop(0)
    monkeypatch.setattr(httpx, "request", pide)
    motor(monkeypatch, "claude")
    texto = dict(type="text", text=json.dumps(FICHA))
    respuestas += [httpx.Response(200, json=dict(stop_reason="end_turn", content=[dict(type="thinking", thinking=""), texto])),
                   httpx.Response(200, json=dict(stop_reason="refusal", content=[]))]
    f = ia.ficha(Path("v.mp4"), "d", "n", [])
    assert f["caja"] == "Recetas" and f["voz"] == "hola"
    contenido = pedidos[0][2]["messages"][0]["content"]
    assert contenido[0]["type"] == "image" and "hola" in contenido[1]["text"] and pedidos[0][1]["x-api-key"] == "x"
    with pytest.raises(ia.Rechazo):
        ia.ficha(None, "d", "n", [])

    motor(monkeypatch, "openrouter")
    vale = httpx.Response(200, json=dict(choices=[dict(message=dict(content="Claro:\n```json\n" + json.dumps(FICHA) + "\n```"))]))
    respuestas += [httpx.Response(404, text="no image support"), vale]   # sin imágenes, a la segunda
    pedidos.clear()
    assert ia.ficha(Path("v.mp4"), "d", "n", [])["titulo"] == "Arroz"
    assert isinstance(pedidos[0][2]["messages"][0]["content"], list) and isinstance(pedidos[1][2]["messages"][0]["content"], str)
    respuestas += [httpx.Response(429, text="cuota")]
    with pytest.raises(ia.Espera):
        ia.ficha(Path("v.mp4"), "d", "n", [])


def programa(carpeta, nombre, codigo):
    """Un programa de mentira en el PATH: con #! en Linux y Mac, y como .cmd en Windows (así los instala npm)"""
    f = carpeta / nombre
    f.write_text(f"#!{sys.executable}\n{codigo}", encoding="utf-8")
    f.chmod(0o755)
    if os.name == "nt":
        (carpeta / f"{nombre}.cmd").write_text(f'@"{sys.executable}" "{f}" %*\n')


def test_programas(monkeypatch, tmp_path):
    for nombre in ("claude", "codex", "opencode"):
        resultado = json.dumps(dict(type="result", is_error=False, result=json.dumps(FICHA)), separators=(",", ":")) if nombre == "claude" else json.dumps(FICHA)
        programa(tmp_path, nombre, "import os, sys\nsys.stdin.read()\n"
                 f"assert 'IA_CLAVE' not in os.environ and 'ZERNIO_API_KEY' not in os.environ\nprint({resultado!r})\n")
    monkeypatch.setenv("PATH", str(tmp_path))
    for nombre in ("claude-code", "codex", "opencode-app"):
        motor(monkeypatch, nombre, "")
        assert not motores.problema() and ia.ficha(Path("v.mp4"), "d", "n", [])["titulo"] == "Arroz"
    monkeypatch.setattr(config, "PERMITIDOS", {"*"})
    assert "personal" in motores.problema()
    programa(tmp_path, "opencode", "raise SystemExit(1)\n")
    with pytest.raises(ia.Espera):
        ia.ficha(None, "d", "n", [])


def test_asistente_guarda(monkeypatch, tmp_path):
    env = tmp_path / ".env"
    env.write_text("# nota\nIA=gemini\nPUERTO=9000\n")
    monkeypatch.setattr(asistente, "ENV", env)
    asistente.guardar(IA="ollama", IA_MODELO="m\nPUERTO=1")
    assert env.read_text() == "# nota\nIA=ollama\nPUERTO=9000\nIA_MODELO=m PUERTO=1\n"
    assert os.name == "nt" or env.stat().st_mode & 0o77 == 0   # Windows no tiene estos permisos


def test_se_puede_leer_el_audio(tmp_path):
    """Las versiones de av y faster-whisper instaladas se entienden: si no, no habría transcripción."""
    import wave
    audio = pytest.importorskip("faster_whisper.audio")
    with wave.open(str(tmp_path / "a.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\0\0" * 16000)
    assert abs(len(audio.decode_audio(str(tmp_path / "a.wav"))) - 16000) < 200


def test_asistente_usuarios_y_direccion(monkeypatch):
    dicho = iter(["ana perez", "@Ana, ", "n", "@ana,luis.g", ""])
    monkeypatch.setattr("builtins.input", lambda *_: next(dicho))
    assert asistente._usuarios() == "ana,luis.g"
    monkeypatch.setattr(config, "URL", "http://localhost:8472")
    monkeypatch.setattr(asistente, "_tailscale", lambda: "https://pc.x.ts.net:8472")
    assert asistente._direccion() == "https://pc.x.ts.net:8472"
    monkeypatch.setattr(asistente, "_tailscale", lambda: "")
    assert asistente._direccion() == "http://localhost:8472"


def test_encargos(mundo, monkeypatch):
    mundo["mensajes"] = [mensaje(1)]
    vuelta()
    monkeypatch.setattr(ia, "ficha", lambda *a: dict(FICHA, voz="déjalo tapado"))
    monkeypatch.setattr(video, "Descarga", Falsa)
    c, otro = TestClient(web.app), TestClient(web.app)
    c.get("/b/" + llave())
    otro.get("/b/" + llave(uid="p2"))
    ident = c.get("/api/datos").json()["reels"][0]["id"]
    accion = config.BOTONES["Recetas"][0]
    pide = lambda quien=c, **d: quien.post("/api/hacer", json=dict(dict(id=ident, accion=accion), **d), headers=ORIGEN).status_code  # noqa: E731
    hecho = lambda: c.get("/api/datos").json()["reels"][0]["hecho"][accion]  # noqa: E731

    def hace():
        with db.conectar() as con:
            con.execute("UPDATE encargo SET espera=0")
            con.commit()
            return cola.encargo(con)
    assert pide(accion="Otra") == 400 and pide(otro) == 409 and pide() == 200
    assert not hace()   # espera a que el reel esté analizado
    analiza()
    pedidos = []
    monkeypatch.setattr(motores, "preguntar", lambda t, fotos, esquema: pedidos.append(t) or '{"texto": "- [ ] Arroz: 200 g"}')
    motor(monkeypatch, "claude")
    assert hace() and not hace() and hecho() == dict(estado="lista", texto="- [ ] Arroz: 200 g", extra="")
    assert "déjalo tapado" in pedidos[0] and "{reel}" not in pedidos[0]
    assert pide(extra="para 2") == 200 and hecho()["estado"] == "cola" and hace() and "para 2" in pedidos[1]

    def falla(*a):
        raise ia.Espera("429")
    monkeypatch.setattr(motores, "preguntar", falla)
    assert pide() == 200 and hace() and hace() and hecho()["estado"] == "cola" and hace() and hecho()["estado"] == "fallo"
    for _ in range(config.LIMITE_MES * 5 - 3):
        assert pide() == 200
    assert pide() == 409
    assert c.post("/api/borrar", headers=ORIGEN).status_code == 200
    with db.conectar() as con:
        assert not con.execute("SELECT 1 FROM encargo").fetchone()


def test_plantilla():
    assert set(config.BOTONES) <= set(config.CAJAS) and all(config.BOTONES.values())
    assert all("{reel}" in t for t in config.ACCIONES.values())


def test_une_imagen_y_sonido(tmp_path):
    """YouTube los da por separado."""
    import wave
    av = pytest.importorskip("av")
    with av.open(str(tmp_path / "v.mp4"), "w") as f:
        p = f.add_stream("mpeg4", rate=25)
        p.width, p.height, p.pix_fmt = 64, 64, "yuv420p"
        f.mux([*p.encode(av.VideoFrame(64, 64, "yuv420p")), *p.encode(None)])
    with wave.open(str(tmp_path / "a.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\0\0" * 16000)
    with av.open(str(tmp_path / "a.wav")) as de, av.open(str(tmp_path / "a.m4a"), "w", format="mp4") as f:
        p = f.add_stream("aac", rate=16000)
        for marco in de.decode(audio=0):
            f.mux(p.encode(marco))
        f.mux(p.encode(None))
    video._unir(tmp_path / "v.mp4", tmp_path / "a.m4a", tmp_path / "todo.mp4")
    with av.open(str(tmp_path / "todo.mp4")) as f:
        assert sorted(s.type for s in f.streams) == ["audio", "video"]
