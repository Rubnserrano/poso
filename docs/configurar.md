# Configurar Poso

Se puede hacer de tres maneras: con las preguntas (`python3 empezar.py ia` y `python3 empezar.py dm`), escribiendo el archivo `.env` a partir de `.env.example`, o con variables del sistema, que mandan sobre el archivo.

## La IA

| `IA=` | Qué necesita | Cómo ve el vídeo |
|---|---|---|
| `gemini` | clave | entero |
| `claude` | clave | fotogramas y transcripción |
| `openai`, `opencode`, `openrouter` | clave y `IA_MODELO` | fotogramas y transcripción |
| `ollama` | `IA_MODELO`, ya descargado | fotogramas y transcripción |
| `otra` | `IA_URL` y `IA_MODELO`; clave si la pide | fotogramas y transcripción |
| `claude-code`, `codex`, `opencode-app` | tener el programa instalado y con la sesión iniciada | fotogramas y transcripción |

- **Clave:** en `IA_CLAVE`, o en la variable habitual de cada una (`GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`…).
- **Modelo:** `IA_MODELO` cambia el de por defecto. Para gastar menos con Claude, `claude-haiku-5-5`.
- **Transcripción:** se hace en tu ordenador con Whisper. La primera vez descarga medio giga; `WHISPER=base` pesa menos y acierta menos.
- **Modelos sin imágenes:** si no las aceptan, se usan solo la transcripción y la descripción.
- **Con tu suscripción:** Claude Code, Codex y OpenCode se usan sin herramientas y en una carpeta vacía. Son para tu uso personal: si abres Poso a otras personas, usa una clave.

Para probarla con un vídeo: `python3 empezar.py probar URL`

## Las cajas

Están en `plantilla.toml`: qué se saca del vídeo en cada una, qué botones tiene y qué se le pide a la IA con cada botón. Por ejemplo, para estudiar y para cocinar:

```toml
[cajas]
Temario = "el concepto, su definición y un ejemplo"
Recetas = "ingredientes con cantidades, pasos en orden y tiempos"

[botones]
Temario = ["Tarjetas"]
Recetas = ["Lista de la compra"]

[acciones]
"Tarjetas" = "Haz diez tarjetas de pregunta y respuesta con esto:\n\n{reel}"
"Lista de la compra" = "Haz la lista de la compra: una casilla por ingrediente, con su cantidad.\n\n{reel}"
```

## DMs de Instagram

Los pasos están en la [guía](guia.md#2-por-dm-y-en-el-móvil). `PERMITIDOS` es la lista de quién puede usarlo, y `URL` tiene que ser una dirección que se abra desde el móvil.

## En un servidor

Hace falta un Linux con [Docker](https://get.docker.com), 2 GB de memoria, los puertos 80 y 443 abiertos y un dominio que apunte a él.

```bash
git clone https://github.com/rubnserrano/poso && cd poso
./servidor.sh poso.midominio.com
./servidor.sh dm
```

La primera orden pregunta la IA, pone el HTTPS y da tu enlace; Poso vuelve a arrancar solo si el servidor se reinicia. La segunda enciende los DMs. Para actualizar: `git pull` y la primera otra vez.

- **Si ya hay otra web en ese servidor:** `SIN_HTTPS=1 ./servidor.sh poso.midominio.com`, y que tu proxy mande ese dominio a `127.0.0.1:8472`.
- **Comprueba las descargas:** `./servidor.sh probar URL`. Instagram puede bloquear las direcciones de algunos servidores.
- **Copia de seguridad:** la carpeta `datos/` y el archivo `.env`.

## Conectar tu IA al buzón

En «Lo que sé», «Conectar con tu IA» crea una dirección MCP secreta y de solo lectura.

- **Claude Code**, con Poso en tu ordenador o en un servidor: `claude mcp add --transport http poso TU-DIRECCIÓN`
- **Claude o ChatGPT en la web o el móvil:** Poso tiene que estar en una dirección pública con HTTPS.

De cada reel que te quedas ve la idea, los puntos, el gancho, la estructura, la imagen, tu nota, la fecha y lo que se dice. Puedes pedirle:

- «Aplica a esta web la animación que guardé ayer.»
- «¿Qué guardé este mes?»
- «Busca los mejores ganchos que he guardado y dime qué tienen en común.»
- «Hazme un guion con lo que funciona en los vídeos que he guardado.»

## Antes de abrirlo a otras personas

- `yt-dlp` no es oficial: puede fallar o quedar bloqueado, sobre todo desde servidores. Entonces la ficha sale de la descripción y se avisa.
- Gemini exige el plan de pago para dar servicio en Europa, y en el gratuito Google puede usar lo que envías.
- Guardas datos de otros. Completa `web/privacidad.html` con quién es el responsable y cómo contactar.
- Usa HTTPS: `servidor.sh` lo pone solo.

## Cómo está hecho

`zernio.py` lee los DMs, `video.py` baja el vídeo, `ia.py` escribe la ficha con lo que haya en `motores.py`, `cola.py` los une y borra el vídeo, `web.py` sirve los buzones y `mcp.py` los conecta con tu IA. Todo se guarda en `datos/`.

Otra IA compatible con OpenAI es una línea en la tabla de `motores.py`.

Tests: `.venv/bin/pip install pytest && .venv/bin/python -m pytest`
