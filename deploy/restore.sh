#!/usr/bin/env bash
# Restauration : deploy/restore.sh /var/backups/teachers/db-AAAAMMJJ-HHMM.dump [/var/backups/teachers/private_media-....tgz]
set -euo pipefail
cd "$(dirname "$0")/.."
COMPOSE="docker compose -f docker-compose.prod.yml"
DUMP="${1:?Chemin du fichier .dump}"
read -r -p "La base actuelle va être remplacée par $DUMP. Taper OUI pour continuer : " ok
[ "$ok" = "OUI" ] || exit 1
$COMPOSE stop web worker beat
$COMPOSE exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner' < "$DUMP"
if [ -n "${2:-}" ]; then
  $COMPOSE run --rm --no-deps -T web sh -c 'rm -rf /app/private_media/* && tar xzf - -C /app' < "$2"
fi
$COMPOSE up -d
echo "Restauration terminée."
