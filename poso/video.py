"""Del enlace al archivo, con yt-dlp y sin cuenta. Solo Instagram, TikTok y YouTube Shorts."""
import re
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from . import config

_SITIOS = (
    (r"(?:www\.|m\.)?instagram\.com", r"/(?:[\w.]+/)?(?:reels?|p|tv)/([\w-]{5,40})/?", "https://www.instagram.com/reel/{}/", "ig"),
    (r"(?:www\.|m\.)?tiktok\.com", r"/(@[\w.-]+/video/\d+)/?", "https://www.tiktok.com/{}", "tt"),
    (r"(?:vm|vt)\.tiktok\.com", r"/(\w{5,20})/?", "https://vm.tiktok.com/{}/", "tt"),
    (r"(?:www\.|m\.)?youtube\.com", r"/shorts/([\w-]{11})/?", "https://www.youtube.com/shorts/{}", "yt"),
    (r"youtu\.be", r"/([\w-]{11})/?", "https://www.youtube.com/shorts/{}", "yt"),
)
_URL = re.compile(r"https?://[^\s<>\"]+", re.I)


# YouTube da la imagen y el sonido por separado: se bajan los dos y se unen aquí, sin pedir que nadie instale ffmpeg
_FORMATO = ("b[ext=mp4]/b/(bv[ext=mp4][vcodec^=avc1][protocol=https],ba[ext=m4a][protocol=https])"
            "/(bv[ext=mp4][protocol=https],ba[ext=m4a][protocol=https])")


def _unir(imagen: Path, sonido: Path, destino: Path) -> None:
    import av
    with av.open(str(imagen)) as v, av.open(str(sonido)) as a, av.open(str(destino), "w") as sale:
        pistas = [(c, p, sale.add_stream_from_template(p)) for c, p in ((v, v.streams.video[0]), (a, a.streams.audio[0]))]
        for c, p, q in pistas:
            for paquete in c.demux(p):
                if paquete.dts is not None:
                    paquete.stream = q
                    sale.mux(paquete)


class NoSeBaja(Exception):
    pass


def reconocer(url: str) -> tuple[str, str] | None:
    """(clave, enlace limpio) o None si no es de un sitio admitido. A yt-dlp no llega ninguna otra dirección."""
    try:
        p = urlsplit(url.strip())
        raro = p.port or p.username or p.password
    except ValueError:
        return None
    if raro or p.scheme not in ("http", "https"):
        return None
    for sitio, ruta, limpio, prefijo in _SITIOS:
        if re.fullmatch(sitio, p.hostname or "", re.I) and (m := re.fullmatch(ruta, p.path)):
            return f"{prefijo}:{m[1]}", limpio.format(m[1])
    return None


def enlaces(texto: str) -> list[tuple[str, str]]:
    return list(dict.fromkeys(r for u in _URL.findall(texto or "") if (r := reconocer(u.rstrip(".,;)»")))))


def sin_enlaces(texto: str) -> str:
    return " ".join(_URL.sub(" ", texto or "").split())


class Descarga:
    """`with Descarga(url) as d:` → d.ruta, d.autor, d.descripcion, d.duracion. Al salir, el vídeo se borra."""

    def __init__(self, url: str):
        self.url = url

    def __enter__(self):
        import yt_dlp
        (config.DATOS / "tmp").mkdir(parents=True, exist_ok=True)
        self._dir = tempfile.TemporaryDirectory(dir=config.DATOS / "tmp")
        try:
            opciones = dict(quiet=True, no_warnings=True, noprogress=True, noplaylist=True, format=_FORMATO, format_sort=["res:720"],
                            outtmpl=f"{self._dir.name}/v.%(format_id)s.%(ext)s", max_filesize=config.MAX_BYTES, socket_timeout=20,
                            retries=1, cachedir=False,
                            match_filter=yt_dlp.utils.match_filter_func(f"!is_live & duration <=? {config.MAX_SEGUNDOS}"))
            with yt_dlp.YoutubeDL(opciones) as y:
                info = y.extract_info(self.url, download=True) or {}
            partes = {p.suffix: p for p in Path(self._dir.name).glob("v.*")}
            if len(partes) == 2 and {".mp4", ".m4a"} == set(partes):
                self.ruta = Path(self._dir.name) / "todo.mp4"
                _unir(partes[".mp4"], partes[".m4a"], self.ruta)
            else:
                self.ruta = next(iter(partes.values()), None)
            if not self.ruta or self.ruta.suffix not in (".mp4", ".webm", ".mov"):
                raise NoSeBaja("no hay un vídeo que bajar, o es demasiado largo")
        except NoSeBaja:
            self._dir.cleanup()
            raise
        except Exception as e:
            self._dir.cleanup()
            raise NoSeBaja(f"{type(e).__name__}: {str(e)[:200]}") from e
        self.autor = str(info.get("channel") or info.get("uploader_id") or info.get("uploader") or "")[:80]
        self.descripcion = str(info.get("description") or info.get("title") or "")[:3000]
        self.duracion = int(info.get("duration") or 0)
        otras = [str(t.get("url") or "") for t in reversed(info.get("thumbnails") or [])]   # la principal a veces no es JPEG
        self._miniaturas = list(dict.fromkeys(u for u in [str(info.get("thumbnail") or ""), *(u for u in otras if ".jpg" in u)] if u))[:5]
        return self

    def __exit__(self, *_):
        self._dir.cleanup()

    def portada(self, destino: Path) -> None:
        """La miniatura que da la plataforma. Si falla, el reel se queda sin imagen y ya está."""
        for url in self._miniaturas:
            try:
                r = httpx.get(url, timeout=15, follow_redirects=True)
            except (httpx.HTTPError, httpx.InvalidURL):
                continue
            if r.status_code == 200 and r.content[:3] == b"\xff\xd8\xff" and len(r.content) < 3_000_000:
                destino.parent.mkdir(parents=True, exist_ok=True)
                destino.write_bytes(r.content)
                return
