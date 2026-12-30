# Contribuir a Poso

Vale cualquier ayuda: avisar de un fallo, mejorar un texto, proponer un botón o escribir código. No hace falta ser programador para abrir un issue.

## Avisar o proponer

- **Algo falla:** [abre un issue](https://github.com/Rubnserrano/poso/issues/new/choose) con lo que hiciste, lo que esperabas y lo que salió.
- **Tienes una idea:** cuéntala en un issue antes de programarla. Así no trabajas en algo que luego no encaja.
- **Es un problema de seguridad:** no abras un issue. Mira [SECURITY.md](SECURITY.md).

Antes de pegar un registro o una captura, borra las claves, los enlaces de tu buzón (`/b/…`) y los nombres de otras personas.

## Cambiar el código

**1. Haz un fork** con el botón «Fork» de GitHub y descárgalo:

```bash
git clone https://github.com/TU-USUARIO/poso
cd poso
```

**2. Prepara el entorno.** Python 3.11 o posterior.

```bash
python3 -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt pillow pytest
```

**3. Crea una rama** y haz el cambio:

```bash
git switch -c mi-cambio
```

**4. Pruébalo.** Las pruebas no necesitan claves ni gastan IA.

```bash
python -m pytest -q
```

Para verlo en marcha, `python3 empezar.py`. En `http://localhost:8472/demo` está la app con reels de ejemplo, sin configurar nada.

**5. Abre un pull request** contra `main`. Las pruebas se pasan solas.

## Dónde está cada cosa

| Quiero cambiar | Archivo |
|---|---|
| Las cajas, los botones de cada caja y las instrucciones a la IA | `plantilla.toml` |
| La pantalla | `web/index.html` |
| Cómo se descarga un reel | `poso/video.py` |
| Qué se le pide a la IA | `poso/ia.py` |
| Añadir otra IA | `poso/motores.py` |
| Los DMs de Instagram | `poso/zernio.py` |
| Conectar Poso con tu asistente (MCP) | `poso/mcp.py` |
| La instalación | `empezar.py`, `poso/asistente.py` |

## Qué se acepta

- Un cambio por pull request, lo más pequeño posible.
- Si arreglas un fallo, añade una prueba que falle sin tu arreglo.
- Poso es pequeño a propósito. Sin dependencias nuevas salvo que no haya otra forma, y sin botones que no resuelvan un caso real.
- Los textos, cortos y en español claro.
- Nunca subas `.env`, la carpeta `datos/` ni reels de otras personas.
- Puedes usar IA para programar. Revisa y entiende lo que envías.

Al contribuir aceptas que tu cambio se publique con la [licencia MIT](LICENSE) del proyecto y las [normas de convivencia](CODE_OF_CONDUCT.md).
