#!/usr/bin/env bash
# Sauvegarde de la base et des fichiers privés (pièces des tuteurs, preuves de paiement, reçus).
# À lancer chaque nuit par cron :  0 3 * * * /opt/teachers/deploy/backup.sh >> /var/log/teachers-backup.log 2>&1
set -euo pipefail
cd "$(dirname "$0")/.."
COMPOSE="docker compose -f docker-compose.prod.yml"
DEST="${BACKUP_DIR:-/var/backups/teachers}"
KEEP_DAYS="${KEEP_DAYS:-14}"
TS="$(date +%Y%m%d-%H%M)"
mkdir -p "$DEST"

$COMPOSE exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$DEST/db-$TS.dump"
$COMPOSE exec -T web tar czf - -C /app private_media > "$DEST/private_media-$TS.tgz"
find "$DEST" -type f -mtime +"$KEEP_DAYS" -delete

# Copie hors du serveur (recommandé) : configurer rclone puis définir RCLONE_REMOTE, ex. "b2:teachers-backups"
if [ -n "${RCLONE_REMOTE:-}" ]; then
  rclone copy "$DEST" "$RCLONE_REMOTE" --max-age 25h
fi
echo "$(date -Is) sauvegarde OK : $DEST/db-$TS.dump"
