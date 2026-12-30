#!/usr/bin/env bash
# Poso en un servidor, con Docker.
#   ./servidor.sh poso.midominio.com   instala (o actualiza) y arranca
#   ./servidor.sh ia | dm              cambiar de IA | recibir reels por DM
#   ./servidor.sh enlace yo            tu enlace al buzón
#   ./servidor.sh probar URL           analizar un vídeo sin guardarlo
#   ./servidor.sh registro | parar
# Si el servidor ya tiene su propio HTTPS: SIN_HTTPS=1 ./servidor.sh poso.midominio.com
set -euo pipefail
cd "$(dirname "$0")"

pon() { # clave valor
  grep -v "^$1=" .env > .env.nuevo || true
  echo "$1=$2" >> .env.nuevo
  cat .env.nuevo > .env && rm .env.nuevo
}
lee() { sed -n "s/^$1=//p" .env | tail -1; }
poso() { docker compose run --rm "$@"; }
arranca() {
  if [ "$(lee SIN_HTTPS)" = 1 ]; then docker compose up -d "$@"; else docker compose --profile https up -d "$@"; fi
}

docker compose version > /dev/null 2>&1 || { echo "Falta Docker: curl -fsSL https://get.docker.com | sh"; exit 1; }
[ -f .env ] || [[ "${1:-}" == *.* ]] || { sed -n '2,8s/^# \{0,1\}//p' "$0"; exit 1; }

case "${1:-}" in
  ia|dm) poso poso "$1"; arranca --force-recreate ;;
  enlace|probar) poso poso "$@" ;;
  registro) docker compose logs -f --tail 50 poso ;;
  parar) docker compose --profile https down ;;
  *.*)
    [[ "$1" =~ ^[a-zA-Z0-9.-]+$ ]] || { echo "Solo el dominio, sin https://"; exit 1; }
    mkdir -p datos; touch .env; chmod 600 .env
    pon DOMINIO "$1"; pon URL "https://$1"; pon SIN_HTTPS "${SIN_HTTPS:-$(lee SIN_HTTPS)}"
    # Dentro del contenedor no se usa root aunque el servidor se maneje como root
    if [ "$(id -u)" = 0 ]; then pon PUID 1000; pon PGID 1000; chown -R 1000:1000 datos .env
    else pon PUID "$(id -u)"; pon PGID "$(id -g)"; fi
    docker compose build -q
    [ -n "$(lee IA)" ] || poso poso ia || true
    arranca --force-recreate
    poso poso enlace yo ;;
  *) sed -n '2,8s/^# \{0,1\}//p' "$0"; exit 1 ;;
esac
