"""Para las IAs que no ven vídeos: unos fotogramas y lo que se dice, sacados en este ordenador."""
import io
import logging
from pathlib import Path

from . import config

log = logging.getLogger("poso.material")
FOTOS = 8


def fotogramas(ruta: Path) -> list[bytes]:
    import av
    salida = []
    with av.open(str(ruta)) as c:
        pista = c.streams.video[0]
        total = c.duration or 0
        for i in range(FOTOS):
            c.seek(int((i + .5) * total / FOTOS))
            f = next(c.decode(pista), None)
            if f:
                imagen, b = f.to_image(), io.BytesIO()
                imagen.thumbnail((768, 768))
                imagen.convert("RGB").save(b, "JPEG", quality=80)
                salida.append(b.getvalue())
    return salida


def voz(ruta: Path) -> str:
    from faster_whisper import WhisperModel
    modelo = WhisperModel(config.WHISPER, device="cpu", compute_type="int8")   # se suelta al acabar: ocupa medio giga
    trozos, _ = modelo.transcribe(str(ruta), vad_filter=True, beam_size=1)
    return " ".join(t.text.strip() for t in trozos)[:20000]


def de(ruta: Path) -> tuple[list[bytes], str]:
    fotos, texto = [], ""
    try:
        fotos = fotogramas(ruta)
    except Exception as e:
        log.warning("Sin fotogramas: %s: %s", type(e).__name__, e)
    try:
        texto = voz(ruta)
    except Exception as e:   # un vídeo sin sonido también acaba aquí
        log.warning("Sin transcripción: %s: %s", type(e).__name__, e)
    return fotos, texto
