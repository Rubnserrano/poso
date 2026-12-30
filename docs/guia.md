# Guía de Poso

Tres pasos. Con el primero ya funciona; los otros dos son por si quieres más.

## 1. En tu ordenador

```bash
git clone https://github.com/rubnserrano/poso && cd poso
python3 empezar.py
```

1. Elige tu IA con un número.
2. Se abre tu buzón. Pulsa **Añadir reel** y pega un enlace de Instagram, TikTok o YouTube Shorts.
3. Cuando salga la idea, arrastra el reel a **Fuera**, **Aprender** o **Hacer**.

Para pararlo, Ctrl+C. Para volver, el mismo comando y `http://localhost:8472`.

## 2. Por DM y en el móvil

**Antes:**

- Crea una cuenta de Instagram para tu Poso y pásala a profesional. Es gratis, en los ajustes de Instagram.
- Conéctala en [zernio.com](https://zernio.com) y copia tu clave de API. Zernio usa la API oficial de Meta.
- Instala [Tailscale](https://tailscale.com/download) en el ordenador y en el móvil, con la misma cuenta. Así abres el buzón desde el móvil sin publicarlo en internet.

**Después:**

```bash
python3 empezar.py dm
```

Pega la clave, elige la cuenta que recibe los reels y escribe tu usuario de Instagram. Te dará un comando de Tailscale: ejecútalo una vez.

Arranca con `python3 empezar.py` y comparte un reel con la cuenta de tu Poso, como con cualquier amigo. Te contesta con tu enlace.

- Lo que escribas justo después del reel («para la web nueva») se guarda como nota.
- Si pierdes el enlace, escríbele «enlace».
- A quien no esté en tu lista ni se le abre la conversación ni se le contesta.

## 3. Siempre encendido

En un servidor Linux con 2 GB de memoria, [Docker](https://get.docker.com) y un dominio que apunte a él:

```bash
git clone https://github.com/rubnserrano/poso && cd poso
./servidor.sh poso.midominio.com
./servidor.sh dm
```

El primero pone el HTTPS y te da tu enlace. El segundo enciende los DMs. No lo tengas a la vez en tu ordenador con la misma cuenta: contestarían los dos.

Con el servidor también puedes ir a **Lo que sé**, pulsar **Conectar con tu IA** y preguntarle a tu Claude o a tu ChatGPT por lo que guardaste. Con Claude Code [no hace falta servidor](configurar.md#conectar-tu-ia-al-buzón).

Si lo vas a abrir a más gente, lee antes [esto](configurar.md#antes-de-abrirlo-a-otras-personas).

## Si algo falla

| Pasa | Haz |
|---|---|
| «La IA no contesta bien» | `python3 empezar.py ia` y elige otra, o inicia sesión en tu programa |
| Mando un reel y no contesta | Mira en la terminal a quién lee los DMs: ¿está tu usuario, bien escrito? Repite `python3 empezar.py dm` |
| El enlace no se abre en el móvil | Enciende Tailscale en el móvil y comprueba que ejecutaste el comando que te dio |
| «No se ha podido ver el vídeo» | Es de una cuenta privada, lo han borrado o Instagram no deja bajarlo |
| La primera idea tarda mucho | Está descargando lo que necesita para escuchar los vídeos. Solo pasa una vez |
