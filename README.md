# Poso

Mandas un reel por DM, decides en cinco segundos y se queda lo que te enseñó.

1. **Buzón.** Compartes un reel con la cuenta de Poso, como con cualquier amigo. También puedes pegar un enlace de Instagram, TikTok o YouTube Shorts.
2. **Triaje.** Lo arrastras a Fuera, Aprender o Hacer.
3. **Lo que sé.** Queda una idea por reel; si varios dicen lo mismo, se juntan. Tu Claude o tu ChatGPT pueden leerlo.

## Probarlo

Hace falta Python 3.11 o posterior y una [clave de Gemini](https://aistudio.google.com/apikey).

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env                 # pon GEMINI_API_KEY
.venv/bin/python -m poso enlace yo   # tu enlace al buzón
.venv/bin/python -m poso             # déjalo en marcha y abre el enlace
```

En `/demo` hay una versión con reels inventados que no necesita ninguna clave.

## Recibir DMs de Instagram

1. Crea una cuenta profesional de Instagram para Poso y conéctala a [Zernio](https://zernio.com), que usa la API oficial de Meta.
2. Rellena en `.env` `ZERNIO_API_KEY`, `ZERNIO_CUENTA` (el id de la cuenta en Zernio) y `PERMITIDOS`.
3. Pon en `URL` la dirección con la que se abre desde el móvil.

A quien no está en `PERMITIDOS` ni se le abre la conversación ni se le contesta. La primera vez, Poso responde con el enlace al buzón.

## Hacerlo tuyo

Todo está en `plantilla.toml`: las cajas, qué se saca del vídeo en cada una y tus propias acciones. Por ejemplo, para estudiar:

```toml
[cajas]
Temario = "el concepto, su definición y un ejemplo"
Técnicas = "la técnica de estudio y cómo aplicarla"

[acciones]
"Tarjetas" = "Haz diez tarjetas de pregunta y respuesta con esto:\n\n{reel}"
```

## Conectar tu IA

En «Lo que sé», «Conectar con tu IA» crea una dirección MCP secreta y de solo lectura. La IA tiene que poder llegar a ella, así que Poso necesita estar en una dirección pública con HTTPS.

## Antes de abrirlo a otras personas

- La descarga de vídeos usa `yt-dlp`, que no es oficial: puede fallar o quedar bloqueada, sobre todo desde servidores. Entonces la ficha sale de la descripción y se avisa.
- Las condiciones de Gemini exigen el plan de pago para dar servicio en Europa, y en el gratuito Google puede usar lo que envías.
- Guardas datos de otros. Revisa `web/privacidad.html` y completa quién es el responsable y cómo contactar.
- Poso escucha solo en `127.0.0.1`. Pon delante un proxy con HTTPS.

## Cómo está hecho

`zernio.py` lee los DMs, `video.py` baja el vídeo, `ia.py` saca la ficha con Gemini, `cola.py` los une y borra el vídeo, `web.py` sirve los buzones y `mcp.py` los conecta con tu IA. Todo se guarda en `datos/poso.sqlite3`.

Tests: `pip install pytest && python -m pytest`

Licencia MIT.
