# Mettre Teachers en ligne, étape par étape

Architecture : un serveur (VPS) Ubuntu avec Docker. Six conteneurs :

| Conteneur | Rôle |
| --- | --- |
| `caddy` | Sert la PWA, relaie `/api` et `/admin` vers Django, obtient et renouvelle le certificat HTTPS tout seul |
| `web` | Django + gunicorn (applique les migrations et collectstatic à chaque démarrage) |
| `worker` | Tâches de fond Celery (notifications, e-mails, PDF, événements) |
| `beat` | Horloge Celery : génération des séances, rappels, surveillance des retards, facturation, bilans, concours |
| `db` | PostgreSQL 16 |
| `redis` | File des tâches |

Fichiers du dépôt : `docker-compose.prod.yml`, `deploy/Caddyfile`, `.env.production.example`,
`deploy/backup.sh`, `deploy/restore.sh`, `deploy/update.sh`.

Durée : environ 1 h 30 la première fois, propagation DNS comprise.

---

## Étape 0 — Ce qu'il faut avoir sous la main

- Le **nom de domaine** acheté (exemple ci-dessous : `teachers-cm.com`) et l'accès à sa zone DNS.
- Un compte **Brevo** (ou Mailjet, Amazon SES…) pour envoyer les e-mails.
- Votre fichier `.env` local (VS Code) : on y reprend les clés **VAPID** et la clé **IA** (Groq).

## Étape 1 — Louer le serveur

- Fournisseur en Europe, le plus proche du Cameroun : Hetzner (Allemagne), OVHcloud ou Scaleway (France).
- Système : **Ubuntu 24.04 LTS**. Taille de départ : **4 vCPU / 8 Go de RAM / 80 Go de disque**.
- À la création, ajoutez votre **clé SSH** (sur le Mac : `cat ~/.ssh/id_ed25519.pub`, sinon `ssh-keygen -t ed25519` d'abord).
- Notez l'**adresse IP** du serveur.

## Étape 2 — Pointer le domaine vers le serveur

Chez le registraire du domaine, zone DNS :

| Type | Nom | Valeur |
| --- | --- | --- |
| A | `@` | IP du serveur |
| A | `www` | IP du serveur |
| AAAA (si le serveur a une IPv6) | `@` et `www` | IPv6 du serveur |

Vérifier depuis le Mac (peut prendre de 5 min à quelques heures) : `ping teachers-cm.com` doit répondre avec l'IP du serveur.

## Étape 3 — Préparer le serveur

```bash
ssh root@IP_DU_SERVEUR

apt update && apt upgrade -y
apt install -y git ufw unattended-upgrades
ufw allow OpenSSH && ufw allow 80 && ufw allow 443 && ufw --force enable
curl -fsSL https://get.docker.com | sh
docker compose version        # doit afficher une version 2.x
```

## Étape 4 — Récupérer le code (dépôt privé)

Sur le serveur, créez une clé de déploiement en lecture seule :

```bash
ssh-keygen -t ed25519 -f ~/.ssh/teachers_deploy -N ""
cat ~/.ssh/teachers_deploy.pub
```

Sur GitHub : dépôt `teachers` → **Settings → Deploy keys → Add deploy key**, collez la clé, **sans** cocher « Allow write access ».

```bash
cat >> ~/.ssh/config <<'EOF'
Host github.com
  IdentityFile ~/.ssh/teachers_deploy
EOF
git clone git@github.com:FranckJoshuaMbogne/teachers.git /opt/teachers
cd /opt/teachers
```

## Étape 5 — Les réglages (`.env`)

```bash
cp .env.production.example .env
openssl rand -hex 32     # → DJANGO_SECRET_KEY
openssl rand -hex 32     # → JWT_SECRET
openssl rand -hex 16     # → mot de passe PostgreSQL
nano .env
```

À remplir :

- `DOMAIN`, `ACME_EMAIL`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, `PUBLIC_APP_URL` : votre domaine.
- `DJANGO_SECRET_KEY`, `JWT_SECRET` : les deux clés générées.
- `POSTGRES_PASSWORD` **et** le même mot de passe dans `DATABASE_URL` (`postgres://teachers:MOT_DE_PASSE@db:5432/teachers`).
- E-mail : `EMAIL_HOST_USER` et `EMAIL_HOST_PASSWORD` (Brevo → *SMTP & API* → clé SMTP), `DEFAULT_FROM_EMAIL`.
- `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY` : **les mêmes** que dans votre `.env` local (sinon les abonnements push existants ne marchent plus).
- `AI_API_KEY` : votre clé Groq.

Puis : `chmod 600 .env`. Ce fichier ne doit jamais aller sur GitHub.

**E-mails qui arrivent (pas en spam)** : dans Brevo, *Expéditeurs, domaines → Ajouter un domaine*, puis copiez dans la zone DNS
les enregistrements qu'il donne (SPF, DKIM, et un DMARC `v=DMARC1; p=none;`). Attendez la validation dans Brevo.

## Étape 6 — Démarrer

```bash
cd /opt/teachers
docker compose -f docker-compose.prod.yml run --rm --no-deps caddy caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml ps
```

La première construction prend 5 à 10 minutes. Tous les services doivent être `running` (`web` passe `healthy` après environ 1 minute).
Le certificat HTTPS : `docker compose -f docker-compose.prod.yml logs caddy | grep -i certificate`.

Ouvrez `https://teachers-cm.com` : la page d'accueil doit s'afficher avec le cadenas.

## Étape 7 — Initialiser les données et le compte admin

```bash
alias dc='docker compose -f /opt/teachers/docker-compose.prod.yml'
dc exec web python manage.py seed_referential     # classes, séries, matières, villes, quartiers
dc exec web python manage.py seed_catalog         # offres (prix à fixer dans l'admin)
dc exec web python manage.py seed_contests        # concours (non publiés, dates à saisir)
dc exec web python manage.py seed_knowledge       # base de l'assistant Direction
dc exec web python manage.py check_ai             # teste la clé IA
dc exec web python manage.py createsuperuser      # votre compte admin
```

Ouvrez `https://teachers-cm.com/admin/` : à la première connexion, scannez le QR code avec Google Authenticator
(ou Microsoft Authenticator, 1Password…) et saisissez le code. **Ne lancez pas `seed_demo` ni le mode démo en production.**

## Étape 8 — Réglages dans l'admin avant d'ouvrir

1. **Moyens de paiement** : numéros Orange Money / MTN MoMo marchands, nom du bénéficiaire, instructions.
2. **Catalogue** : prix des offres par classe.
3. **Service** : nom et numéro de téléphone du service client.
4. **Concours** : dates, puis publication.
5. **IA** : fonctions activées et quotas.
6. **Réglages du matching** : poids, si besoin.

## Étape 9 — Tester comme un vrai utilisateur

Sur votre téléphone, en 4G :

1. Ouvrir le site, **installer l'appli** (« Télécharger l'appli »).
2. Créer un compte parent avec votre e-mail : le **code arrive** par e-mail ?
3. Autoriser les notifications ; depuis l'admin, valider le compte : la **notification push** arrive ?
4. Postuler comme tuteur avec un autre numéro, valider, affecter, programmer un créneau, démarrer une séance avec le code.
5. Envoyer une preuve de paiement, la valider : le **reçu PDF** s'ouvre ?

## Étape 10 — Sauvegardes (indispensable)

```bash
mkdir -p /var/backups/teachers
/opt/teachers/deploy/backup.sh                     # premier essai
crontab -e
# ajouter la ligne :
0 3 * * * /opt/teachers/deploy/backup.sh >> /var/log/teachers-backup.log 2>&1
```

Chaque nuit : la base et les fichiers privés, gardés 14 jours. **Copie hors du serveur** (recommandé) : installez `rclone`
(`apt install rclone`), configurez un stockage objet chez un **autre** fournisseur (Backblaze B2, Scaleway Object Storage…)
avec `rclone config`, puis ajoutez `RCLONE_REMOTE=nom:dossier` devant la commande dans la crontab.

Restaurer : `deploy/restore.sh /var/backups/teachers/db-AAAAMMJJ-HHMM.dump /var/backups/teachers/private_media-AAAAMMJJ-HHMM.tgz`.
Faites un essai de restauration une fois, sur un serveur de test.

## Étape 11 — Mettre à jour

Sur le Mac : `git push`. Sur le serveur :

```bash
/opt/teachers/deploy/update.sh
```

Le script sauvegarde, récupère le code, reconstruit et redémarre ; les migrations passent au démarrage de `web`.
Coupure : quelques secondes.

## Étape 12 — Surveiller

- **Disponibilité** : UptimeRobot (gratuit) sur `https://teachers-cm.com/api/v1/core/service`, alerte par e-mail ou SMS.
- **Journaux** : `dc logs -f web`, `dc logs -f worker`, `dc logs --since 1h beat`.
- **Espace disque** : `df -h` (les sauvegardes s'accumulent si la purge échoue).

## En cas de problème

| Symptôme | Piste |
| --- | --- |
| Pas de cadenas / erreur de certificat | DNS pas encore propagé, ou ports 80/443 fermés : `dc logs caddy` |
| Erreur 400 « Bad Request » | Domaine absent de `DJANGO_ALLOWED_HOSTS` |
| Erreur CSRF sur l'admin | `DJANGO_CSRF_TRUSTED_ORIGINS` doit contenir `https://votre-domaine` |
| Codes e-mail non reçus | Identifiants SMTP, domaine validé dans Brevo, dossier spam ; `dc logs worker` |
| Pas de rappels ni de factures | Le conteneur `beat` tourne ? `dc ps` |
| `web` redémarre en boucle | `dc logs web` : souvent `DATABASE_URL` ou `DJANGO_SECRET_KEY` (au moins 40 caractères) |

## Ensuite

Quand le site tourne sur le domaine : Google Play (voir `docs/deploiement-et-stores.md`, section 3).
