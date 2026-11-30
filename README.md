# Teachers

Plateforme de cours à domicile au Cameroun (SIL → Terminale, Class 1 → Upper Sixth, sous-systèmes francophone et anglophone), avec suivi des séances pour les parents.

Back-end Python (Django + Django Ninja + PostgreSQL + Celery) et PWA React installable sur Android et iPhone. Architecture en modules : un module = une app Django (`backend/apps/<module>`) et un dossier d'écrans (`frontend/src/modules/<module>`).

## Lot 1 — Socle (livré)

| Module | Contenu |
| --- | --- |
| M00 Noyau (`core`) | Réglages du service (numéro d'urgence), feature flags, bus d'événements (outbox + Celery), envoi SMS enfichable, identifiant de corrélation |
| M01 Identité & accès (`accounts`) | Parent : téléphone + mot de passe + vérification OTP SMS. Élève : matricule aléatoire (`TCH-XXXXXX`) + PIN 4 chiffres. Tuteur : téléphone + PIN 4 chiffres. Verrouillage après 5 PIN faux (15 min), limitation par IP, jetons invalidés à la réinitialisation et à la suspension |
| M02 Profils & foyers (`profiles`) | Parent (domicile, quartier, moyens de paiement souhaités), enfants (classe, série, matières, tuteur unique ou par matière, consentement parental), tuteurs (part par défaut 70 %) |
| M03 Référentiel (`referential`) | 26 classes, 11 séries, 26 matières (sans géographie, histoire, ECM), Douala et Yaoundé avec leurs quartiers. Tout est modifiable dans le back-office |
| M05 Audit (`audit`) | Journal en écriture seule (PIN réinitialisé, suspension, validation, échecs de connexion…) et consentements |
| M06 PWA (`frontend`) | Accueil 3 rôles, espaces parent / élève / tuteur, bouton flottant « Besoin d'aide ? » (numéro du service uniquement) |
| M13 (squelette, `matching`) | Affectation élève ↔ tuteur ↔ matière, avec pourcentage ajustable par affectation |

Règles appliquées dans le code :

- Le parent et l'élève ne voient jamais le numéro d'un tuteur (vérifié par un test).
- PIN oublié : bouton « Réinitialiser » (tuteur pour ses élèves, admin pour les tuteurs). Le nouveau PIN s'affiche une seule fois.
- « Suspendre » (admin, motif obligatoire) : le parent et tous ses enfants perdent l'accès immédiatement ; « Réactiver » rétablit l'accès.

## Back-office admin

`/admin/` (Django Admin) :

- **Utilisateurs** : actions « Réinitialiser le PIN », « Suspendre le compte parent », « Réactiver ».
- **Parents** : action « Valider le compte parent », enfants visibles en ligne.
- **Élèves** : affectations des tuteurs par matière.
- **Tuteurs** : « Ajouter » crée le compte et affiche le PIN initial ; action « Valider le tuteur ».
- **Réglages du service** : numéro d'urgence affiché aux parents et aux élèves.
- **Journal d'audit**, consentements, référentiel (classes, séries, matières, villes, quartiers).

## Démarrer en local

Prérequis : Python 3.12+, Node 22, PostgreSQL 16 (ou `docker compose up -d`).

```bash
# Back-end
python -m venv .venv && . .venv/bin/activate
pip install -r backend/requirements-dev.txt
cp .env.example .env && export $(grep -v '^#' .env | xargs)
cd backend
python manage.py migrate
python manage.py seed_referential
python manage.py createsuperuser   # puis mettre role = admin dans le back-office
python manage.py runserver

# Front-end (autre terminal)
cd frontend && npm install && npm run dev   # http://localhost:5173
```

En développement, les SMS (codes OTP) s'affichent dans la console du serveur Django.

## Tests

```bash
cd backend && python -m pytest       # 17 tests : parcours d'inscription, PIN, verrouillage, suspension, confidentialité des numéros, admin
cd frontend && npm run build         # vérification TypeScript + build PWA
```

La CI GitHub Actions lance les deux à chaque push.

## API

Documentation interactive : `/api/v1/docs`.

| Méthode | Route | Rôle |
| --- | --- | --- |
| POST | `/api/v1/auth/parent/register` · `/parent/verify-otp` · `/parent/login` · `/parent/otp/resend` | public |
| POST | `/api/v1/auth/learner/login` · `/tutor/login` | public |
| GET | `/api/v1/auth/me` | tous |
| GET, PATCH | `/api/v1/parent/me` | parent |
| GET, POST | `/api/v1/parent/learners` | parent |
| GET | `/api/v1/learner/me` | élève |
| GET | `/api/v1/tutor/me` · `/tutor/learners` | tuteur |
| POST | `/api/v1/tutor/learners/{id}/reset-pin` | tuteur (élèves affectés uniquement) |
| GET | `/api/v1/referential/levels` · `/series` · `/subjects` · `/cities` · `/neighborhoods` | public |
| GET | `/api/v1/core/service` | public |

## Prochains lots

Lot 2 : recrutement des tuteurs (M10), catalogue (M11), diagnostic (M12). Lot 3 : matching, réservations, notifications. Lot 4 : séances avec OTP élève, paiements manuels, finance, chat admin. Détail dans le doc d'architecture du projet.
