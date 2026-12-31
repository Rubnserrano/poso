# Poso

**Guardas reels y no los vuelves a ver.** Te mandas el reel por mensaje a otra cuenta, la de tu Poso. Él lo ve y te saca la idea, y tú decides en cinco segundos.

[![Ver el vídeo de Poso, 43 segundos](docs/portada.jpg)](docs/poso.mp4)

**[Prueba la demo](https://rubnserrano.github.io/poso/#demo)** sin instalar nada.

<sub>Voz generada con IA (ElevenLabs).</sub>

## Empezar

Necesitas Git y Python 3.11 o posterior.

**1. Descárgalo**

```bash
git clone https://github.com/rubnserrano/poso
cd poso
```

**2. Arráncalo.** La primera vez se instala solo.

```bash
python3 empezar.py
```

En Windows: `py empezar.py`

**3. Elige tu IA** con un número. Se abre tu buzón.

**4. Pulsa «Añadir reel»** y pega un enlace de Instagram, TikTok o YouTube Shorts.

**5. Decide:** Fuera, Aprender o Hacer. Si eliges Hacer, Poso te prepara el encargo para tu proyecto, un guion o la forma de probar la idea.

Si tienes Claude Code, Codex u OpenCode con la sesión iniciada, no hace falta ninguna clave. También vale una de Gemini, Claude, OpenAI, OpenCode u OpenRouter, o un modelo tuyo con Ollama.

## Ir a más

| Quiero | Cómo |
|---|---|
| Mandar los reels por DM y verlos en el móvil | [Guía, 10 minutos](docs/guia.md) |
| Usar lo que guardas desde Claude Code, Claude o ChatGPT | [Conéctalo por MCP](docs/configurar.md#conectar-tu-ia-al-buzón) |
| Tenerlo siempre encendido | [En un servidor](docs/guia.md#3-siempre-encendido) |
| Otras cajas: estudio, trabajo, lo que sea | Cambia [`plantilla.toml`](plantilla.toml) y reinicia |
| Todos los ajustes | [docs/configurar.md](docs/configurar.md) |

Los DMs usan [Zernio](https://zernio.com), un servicio externo con plan gratuito. Es opcional: sin él, pegas el enlace.

## Contribuir

Haz un fork, cámbialo y úsalo como quieras. Si algo falla o tienes una idea, [abre un issue](https://github.com/Rubnserrano/poso/issues/new/choose). Si quieres tocar el código, empieza por la [guía para contribuir](CONTRIBUTING.md).

[Licencia MIT](LICENSE).
