#!/usr/bin/env bash
# Mise à jour : récupère le code, reconstruit et redémarre (les migrations passent au démarrage du site).
set -euo pipefail
cd "$(dirname "$0")/.."
COMPOSE="docker compose -f docker-compose.prod.yml"
./deploy/backup.sh
git pull --ff-only
$COMPOSE build
$COMPOSE up -d
docker image prune -f >/dev/null
$COMPOSE ps
