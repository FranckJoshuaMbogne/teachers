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

## Lot 2 — Offre, tuteurs, diagnostic (livré)

| Module | Contenu |
| --- | --- |
| M10 Recrutement (`recruitment`) | Candidature publique « Devenir tuteur » (parcours, quartiers, matières par cycle), vérification du téléphone par SMS puis PIN. Dépôt des pièces (PDF/JPG/PNG, 10 Mo, contenu vérifié) stockées hors du dossier public et lisibles seulement depuis le back-office. Compétences validées une à une, entretiens et tests notés. Validation bloquée tant qu'il manque : pièce d'identité acceptée, diplôme accepté, compétence validée, entretien concluant. Période probatoire de 30 jours. Refus et suspension avec motif |
| M11 Catalogue (`catalog`) | Examens (CEP, BEPC, Probatoire, Bac, FSLC, GCE O/A Level), 10 offres de départ (cours à domicile, remise à niveau, stage de vacances, préparations d'examen). Tarifs indicatifs par cycle, rythme et ville, saisis par l'admin ; sans tarif, la page affiche « Tarif sur devis après diagnostic » |
| M12 Diagnostic (`diagnostics`) | Questionnaire parent (objectifs, moyennes, ressenti, chapitres difficiles, disponibilités). Banque de questions à choix multiple : seules les questions validées par l'équipe pédagogique entrent dans les tests ; toute modification la renvoie en relecture. Test de niveau élève (5 à 15 questions de sa classe, bonne réponse jamais envoyée au téléphone), score par chapitre, niveau de confiance, recommandation. Score actuel par matière visible par le parent, l'élève et le tuteur affecté |
| M22 Tableau de bord (base) | Accueil du back-office : parents à valider, candidatures, pièces à vérifier, élèves sans tuteur, questions à relire, comptes suspendus |
| Double authentification | Obligatoire pour le back-office (TOTP : Google Authenticator, Microsoft Authenticator, Authy). Code non réutilisable, déconnexion après 5 codes faux. Admin qui a perdu son téléphone : supprimer sa ligne dans « Double authentification » |

La banque de questions est vide au départ : l'équipe pédagogique les saisit dans « Questions », puis les valide. Il faut au moins 5 questions validées pour une matière et une classe avant que le test apparaisse chez l'élève.

## Lot 3 — Notifications, matching, calendrier (livré)

| Module | Contenu |
| --- | --- |
| M04 Notifications (`notifications`) | Centre de notifications dans l'application (cloche, non lues), push sur téléphone (Web Push, clés VAPID) et e-mail. Pas de SMS pour l'instant. Préférences par utilisateur ; les alertes de service (tuteur affecté, séance annulée, accès suspendu) partent toujours. Repli vers l'e-mail si le push échoue. Objet d'e-mail générique (aucune information scolaire). Journal de chaque envoi et bouton « Renvoyer » dans le back-office |
| Vérification par e-mail | Le code à 6 chiffres de l'inscription (parent, candidat tuteur) part par e-mail ; l'e-mail devient obligatoire. Passer au SMS plus tard : `VERIFICATION_CHANNEL=sms` + un fournisseur dans `apps/core/sms.py` |
| M13 Matching (`matching`) | Éligibilité (tuteur validé et actif, compétence validée pour la matière et le cycle, quartier desservi ou même ville, capacité, disponibilités compatibles) puis score sur 100 avec explication. Mode « un tuteur pour toutes les matières ». Écran admin « Tuteurs recommandés » avec bouton Affecter (compte parent validé obligatoire). Fin d'affectation avec motif : séances à venir annulées. Pondérations modifiables dans « Réglages du matching » |
| M14 Calendrier (`scheduling`) | Disponibilités hebdomadaires du tuteur (dans son espace). Créneaux hebdomadaires posés par l'admin, refusés hors disponibilités ou en conflit (tuteur ou élève). Séances générées 21 jours à l'avance. Calendrier parent, élève, tuteur ; annulation avec motif (parent ou tuteur, annulation tardive signalée si moins de 12 h avant) ; déplacement par le tuteur avec contrôle des conflits. Rappels 24 h et 1 h avant. Familles suspendues : séances en pause, pas de rappel |

Tâches de fond (production) : un worker Celery et Celery beat doivent tourner avec Redis.

```bash
celery -A config worker -l info
celery -A config beat -l info      # génération des séances (6 h) et rappels (10 min)
```

Les notifications push fonctionnent sur Android (Chrome) et sur iPhone à partir d'iOS 16.4, une fois Teachers ajouté à l'écran d'accueil.

## Lot 4 — Séances suivies, paiements, finance, messagerie (livré)

| Module | Contenu |
| --- | --- |
| M15 Suivi des séances (`tracking`) | Code à 4 chiffres par séance, affiché à l'élève (et au parent en secours), jamais au tuteur. Le tuteur le saisit pour démarrer : heure du serveur, 5 essais maximum, démarrage possible 30 min avant. Fin avec compte rendu obligatoire (notions, exercices, participation, devoirs, recommandation) et durée calculée. Notifications « Cours commencé » et « Cours terminé » au parent. Confirmation par le parent ou d'office après 24 h ; contestation = ticket au support. Alerte si le cours n'a pas démarré 15 min après l'heure, rappel au tuteur qui oublie de terminer, clôture par l'admin avec heure et motif. Sans réseau, démarrage et fin gardés sur le téléphone puis envoyés (« validation différée »). Cours en ligne de secours demandé par le parent ; l'admin colle le lien Google Meet |
| M21 Support (`support`) | Tickets : contestations, incidents (bouton « Signaler un incident »), réponses de l'admin notifiées |
| M19 Paiements (`billing`) | Moyens de paiement configurés par l'admin (numéro, bénéficiaire, étapes). Facture mensuelle par famille, une ligne par affectation (montant fixé par l'admin sur l'affectation). Échéance le 5 du mois suivant, rappels le 25, le dernier jour et le 5. Dérogation de 5, 10 ou 15 jours demandée par le parent avant le 5. Amende de 25 % après l'échéance, annulable par l'admin (cas exceptionnel). Le parent envoie la capture d'écran (contrôle de format, doublons refusés) ; l'admin valide (montant reçu ajustable) ou refuse avec motif. Validation = reçu PDF + crédit des tuteurs (montant × pourcentage de l'affectation). Paiements partiels gérés. Les tuteurs voient les familles en retard, sans montant |
| M23 Finance (`finance`) | Grand livre non modifiable : paiements, crédits tuteurs, versements, dépenses. Versements aux tuteurs (impossible au-delà du solde), dépenses. Rapport mensuel : facturé, encaissé, amendes, reversé, marge brute, dépenses, marge nette, reste à encaisser, soldes des tuteurs ; export CSV pour Excel |
| M24 Messagerie (`chat`) | Discussion privée tuteur ↔ administration (boîte de réception dans le back-office). Groupes créés automatiquement par matière et par quartier à la validation d'un tuteur ; le tuteur les voit et les rejoint ; l'admin publie des annonces et masque des messages. Rafraîchissement toutes les 15 s |

Le montant mensuel d'une famille se saisit sur chaque affectation (fiche élève ou liste des affectations). Les factures du mois sont créées automatiquement (tâche quotidienne) ou avec `python manage.py run_billing`.

## Lot 5 — Évaluations, épreuves PDF, avis, progression (livré)

| Module | Contenu |
| --- | --- |
| M17 Évaluations à domicile (`assessments`) | Le tuteur programme une évaluation (élève, date, chapitres, barème, consignes) : l'élève et le parent sont prévenus. Il la note ensuite avec la réussite par chapitre ; le parent reçoit le résultat. La note devient le score actuel du profil de niveau (points forts / à renforcer) si elle est plus récente que le dernier test |
| M18 Documents & épreuves (`documents`) | PDF déposés par le tuteur pour ses élèves (contrôle du contenu, 15 Mo max, stockage privé). Corrigé publié à une date choisie. Proposition à la bibliothèque : après validation de l'admin, visible par tous les élèves de la même classe et matière. Élève et parent ouvrent le PDF ; une copie reste sur le téléphone pour le relire hors connexion ; « nouveau » tant qu'il n'a pas été ouvert |
| M20 Avis (`reviews`) | Un avis par tuteur et par mois, seulement après une séance confirmée. Note seule publiée tout de suite, commentaire relu par l'admin. À partir de 3 avis, la note moyenne entre dans le score de matching |
| M16 Progression (`progress`) | Courbe par matière (tests et évaluations), chiffres du mois (séances, heures, participation). Le 1er de chaque mois, bilan du mois écoulé envoyé au parent (séances, heures, participation, notes, dernière recommandation) |

## Lot 6 — Concours et IA (livré)

| Module | Contenu |
| --- | --- |
| M30 Concours (`contests`) | Fiche concours (organisateur, niveau d'accès, matières, dates d'inscription, d'épreuve et de résultats, frais, places, source officielle). Saisi et publié par l'admin ; à la publication, les élèves de Terminale / Upper Sixth et leurs parents sont prévenus (les étudiants pour les concours après Licence). Bouton « Suivre » : rappels à l'ouverture des inscriptions, J-7 et J-1 avant la clôture, J-30, J-7 et J-1 avant l'épreuve, jour des résultats ; jamais en double. Changement de dates = alerte aux abonnés. `python manage.py seed_contests` crée 10 grands concours **non publiés et sans dates** : à compléter depuis les communiqués officiels |
| M31 Tests blancs (`contests`) | Sujet tiré au hasard dans la banque de questions validées, chronomètre côté serveur (1 min de tolérance), réponses enregistrées au fil de l'eau, reprise possible, copie ramassée à la fin du temps. Score, réussite par chapitre et corrigé détaillé après remise |
| M40 Passerelle IA (`ai`) | Point de passage unique vers l'IA : interrupteur et quota par fonction dans l'admin, noms, téléphones et e-mails remplacés par des jetons avant envoi, journal (tokens, durée, erreurs). Fournisseur `fake` (sans réseau) ou `anthropic`. En cas de panne, chaque fonction a un repli |
| M42 Plan de préparation (`contests`) | Plan semaine par semaine jusqu'à l'épreuve selon les heures disponibles et le niveau mesuré par matière (matière faible = plus de temps, deux dernières semaines de tests blancs). Proposé par l'IA (réponse vérifiée), sinon plan standard calculé. Objectifs de la semaine envoyés chaque lundi |
| M44 Assistant Direction (`assistant`) | Le tuteur écrit (ou dicte) sa question. Réponse tirée de la base de connaissances gérée par l'admin et de son contexte (élèves, solde, familles en retard — jamais de numéro). Escalade automatique vers la messagerie de la direction si la réponse n'est pas dans le guide, si c'est une décision (argent, exception) ou s'il demande un humain. `python manage.py seed_knowledge` crée 12 articles de départ |

## Lot 7 — Section universitaire et IA avancée (livré)

| Module | Contenu |
| --- | --- |
| Rôle étudiant (`accounts`, `campus`) | Inscription étudiant (nom, téléphone, e-mail, mot de passe) avec code de vérification par e-mail, puis profil : université, filière, niveau (prépa, BTS/HND, Licence, Master, Doctorat) |
| M32 Services universitaires (`campus`) | Demandes sur devis : préparation concours, soutien en cours universitaires, documentation, mémoire / rapport de stage, assistance à domicile, informatique (5 demandes ouvertes max). L'admin chiffre le devis depuis le back-office, l'étudiant accepte ou refuse, paie par Orange Money / MTN MoMo / Wave avec capture d'écran (mêmes contrôles que les parents), l'admin valide : écriture au grand livre (compte dans le rapport financier). Tuteur désigné par l'admin : prévenu, crédité de sa part (70 % par défaut, modifiable par demande), voit la mission sans les coordonnées de l'étudiant |
| M41 Assistant d'étude (`tutoring_ai`) | Pour l'élève, seulement si le parent l'active (« Suivi et progression ») ; toujours disponible pour l'étudiant. Méthode guidée : questions, indices, méthode sur un autre exemple, jamais la réponse d'un devoir. Langue selon le sous-système, quota quotidien, noms masqués avant envoi. 3 questions sur la même notion en 7 jours = le tuteur de la matière est prévenu. Dictée et lecture à voix haute par le téléphone |
| M43 Copilote du tuteur (`tutoring_ai`) | Fin de séance : notes rapides (tapées ou dictées) → brouillon du compte rendu à relire avant envoi. Générateur d'exercices par notion et difficulté ; si l'IA est coupée, exercices tirés de la banque de questions validées |
| M44 Voix | Dictée vocale et lecture des réponses avec la reconnaissance et la synthèse vocales du navigateur (gratuit, rien ne passe par un service payant) dans l'assistant Direction, l'assistant d'étude et le compte rendu |

## Lot 8 — Nouvelle charte et ambiances par matière (livré)

- Nouvelle charte inspirée de l'affiche Makeda : encre `#0E1726`, vert forêt `#1F5E3B`, citron `#8CC63F`, fond papier ; titres Archivo Black Italic, texte Inter (embarqués, hors connexion) ; cartes « ticket », étiquettes citron, nouvelle icône. Détail : `docs/charte-graphique.md`.
- Espace élève aux couleurs de la matière du moment (maths vert, SVT vert citron, physique bleu électrique, littérature blanc…) : barre du haut, bandeau « en cours » qui pulse, grande carte d'accueil, boutons. Couleurs modifiables dans l'admin (Référentiel › Matières). API : `GET /api/v1/learner/theme`.

## Emplois du temps, absences et remplacements (livré)

- **Emploi du temps** (`/admin/emploi-du-temps/`) : grille hebdomadaire couleur matière, filtres tuteur / élève / ville, ajout et arrêt de créneaux réguliers (contrôle des disponibilités et des conflits).
- **Attribution d'un nouvel élève** : la page « Tuteurs recommandés » permet de fixer le créneau en même temps que l'affectation.
- **Absences des tuteurs** : demande depuis l'appli (`/tuteur/absences`), décision de l'admin, puis pour chaque cours : remplaçant sur toute la période, remplaçant pour une seule séance, ou annulation (familles prévenues).
- **Remplaçant temporaire** (un jour, une semaine, un mois…) ou **changement définitif de tuteur** depuis la fiche d'affectation (« Remplacer · changer »). Les séances générées pendant un remplacement vont au remplaçant ; la part tuteur du mois est partagée au prorata des séances assurées.
- **Absences des élèves** : le parent les signale (« Signaler une absence ») ; les séances sont annulées et le tuteur prévenu.
- **Validation manuelle des tuteurs** : action admin « Valider manuellement » (motif obligatoire, tracé dans l'audit) quand le parcours de recrutement n'est pas complet.
- **Groupes automatiques** : chaque tuteur validé rejoint les groupes de ses matières et de ses quartiers (et ceux qu'il ajoute ensuite). Rattrapage : `python manage.py sync_groups` ou l'action admin des groupes.

## Page d'accueil et tests de niveau (livré)

- **Page d'accueil publique** (`/`) : promesse, pourquoi Teachers, comment ça marche, suivi séance par séance, espace élève, offres (prix réels du catalogue), publics, FAQ, bouton « Commencer ». Le choix du profil et la connexion sont sur `/commencer`.
- **Test de niveau côté élève** : carte « Mon niveau » en haut de l'espace élève avec « Passer mon test » ; les matières sans test sont affichées « bientôt » au lieu d'être cachées.
- **Banque de questions** (`/admin/banque-questions/`) : couverture matière × classe des élèves inscrits, bouton « Générer avec l'IA » qui crée des questions **en brouillon** ; le test s'ouvre dès 5 questions validées.

## Mise en production

Guide pas à pas : [`docs/deploiement-production.md`](docs/deploiement-production.md) — serveur Ubuntu + Docker,
`docker-compose.prod.yml` (Caddy avec HTTPS automatique, Django/gunicorn, Celery worker et beat, PostgreSQL, Redis),
réglages dans `.env` (modèle : `.env.production.example`), sauvegardes `deploy/backup.sh`, mises à jour `deploy/update.sh`.

## Installation de l'appli (PWA)

Bouton « Télécharger l'appli » sur l'accueil : lance l'installation directe sur Android / Chrome / Edge, sinon affiche les étapes (Safari sur iPhone, menu Chrome…). Page `/installer` avec toutes les plateformes, à partager par WhatsApp. Badges « Google Play / App Store — bientôt ». Hébergement et publication sur les stores : `docs/deploiement-et-stores.md`.

## Clés à configurer (poste de développement)

Le fichier `.env` à la racine du projet est lu automatiquement (jamais commité). En production, les mêmes variables sont fournies par le serveur.

```bash
cp .env.example .env
cd backend && python manage.py generate_vapid_keys   # une seule fois, coller les 2 lignes dans .env
# dans .env : AI_PROVIDER=groq et AI_API_KEY=gsk_… (gratuit, console.groq.com/keys)
#   ou plus tard AI_PROVIDER=anthropic et ANTHROPIC_API_KEY=sk-ant-…
python manage.py check_ai                            # test de la connexion IA
```

Ne régénérez pas les clés VAPID ensuite : les téléphones déjà abonnés ne recevraient plus les notifications.

## Mode démo

Tableau de bord admin › « Réel · passer en démo » (ou `python manage.py demo on|off|status`). Crée un jeu de données
fictif complet en quelques secondes : 28 familles (Douala, Yaoundé), une quarantaine d'élèves, 12 tuteurs et 3 candidats,
3 mois de séances (dont 2 en cours), comptes rendus, évaluations, épreuves PDF, factures payées / en retard / avec amende,
preuves de paiement à vérifier, grand livre, versements, dépenses, avis, tickets, messagerie, concours et tests blancs,
étudiants et demandes, traces de l'IA. Aucune notification n'est envoyée. Un bandeau « MODE DÉMO » s'affiche dans
l'admin et dans l'appli. Au retour en réel, seuls les objets de démo (et leurs fichiers) sont supprimés ;
les données réelles et le référentiel restent intacts. Comptes : parents `Demo-Teachers-2026`, élèves PIN `2580`,
tuteurs PIN `1357` (identifiants affichés sur la page Mode démo).

## Vérification de l'e-mail (facultative)

Parents et étudiants utilisent la plateforme dès l'inscription. Tant que l'e-mail n'est pas vérifié, un bandeau
« Compte non vérifié » permet de saisir le code ; les notifications restent visibles dans l'appli mais ne sont
envoyées ni en push ni par e-mail.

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
python manage.py seed_catalog
python manage.py generate_vapid_keys   # copier les deux lignes dans .env pour le push
python manage.py createsuperuser   # compte administrateur ; la double authentification sera demandée
python manage.py seed_demo         # comptes de démo (parent, élève, 2 tuteurs, étudiante) — refusé en production
python manage.py runserver

# Front-end (autre terminal)
cd frontend && npm install && npm run dev   # http://localhost:5173
```

En développement, les e-mails (codes de vérification, notifications) s'affichent dans la console du serveur Django.

## Tests

```bash
cd backend && python -m pytest       # 72 tests : inscription, PIN, suspension, confidentialité, recrutement, catalogue, diagnostic, double authentification, notifications, matching, calendrier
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
| POST | `/api/v1/recruitment/apply` · `/recruitment/confirm-phone` | public |
| GET, POST | `/api/v1/recruitment/me` · `/recruitment/me/documents` | tuteur |
| GET | `/api/v1/catalog/offers` · `/catalog/offers/{code}` | public |
| GET, POST | `/api/v1/diagnostics/learners/{id}` | parent (POST), parent / tuteur affecté (GET) |
| GET | `/api/v1/diagnostics/me` · `/diagnostics/tests` | élève |
| POST | `/api/v1/diagnostics/tests/{subject_id}/start` · `/diagnostics/tests/run/{id}/submit` | élève |
| GET, POST | `/api/v1/notifications` · `/{id}/read` · `/read-all` · `/push-subscriptions` · `/preferences` | tous |
| GET | `/api/v1/scheduling/calendar` · `/scheduling/next` | parent, élève, tuteur |
| POST | `/api/v1/scheduling/sessions/{id}/cancel` | parent, tuteur |
| POST | `/api/v1/scheduling/sessions/{id}/reschedule` | tuteur |
| GET, PUT | `/api/v1/scheduling/availability` | tuteur |
| GET | `/api/v1/tracking/codes` · `/tracking/parent/codes` | élève · parent |
| POST | `/api/v1/tracking/sessions/{id}/start` · `/finish` | tuteur |
| POST | `/api/v1/tracking/sessions/{id}/confirm` · `/dispute` · `/online` · `/parent-start` | parent |
| GET, POST | `/api/v1/billing/methods` · `/billing/invoices` · `/{id}/extension` · `/{id}/proofs` · `/{id}/receipt` | parent |
| GET | `/api/v1/billing/tutor/balance` · `/billing/tutor/overdue-families` | tuteur |
| GET, POST | `/api/v1/chat/direct` · `/chat/groups` · `/{id}/join` · `/{id}/messages` | tuteur |
| GET, POST | `/api/v1/assessments` · `/{id}/grade` · `/tutor/assignments` | tuteur (écriture), parent et élève (lecture) |
| GET, POST | `/api/v1/documents/tutor` · `/documents/learner` · `/documents/parent/{id}` · `/documents/{id}/file` | tuteur · élève · parent |
| GET, POST | `/api/v1/reviews` · `/reviews/parent` · `/reviews/tutor` | parent · tuteur |
| GET | `/api/v1/progress/learners/{id}` · `/progress/me` | parent, tuteur affecté · élève |
| GET, POST | `/api/v1/contests` · `/{id}` · `/{id}/follow` · `/{id}/unfollow` · `/{id}/plan` | tous (plan : parent, élève, étudiant) |
| POST, PUT | `/api/v1/contests/mocks/{id}/start` · `/attempts/{id}/answers` · `/attempts/{id}/submit` | élève, étudiant |
| GET, POST | `/api/v1/assistant/direction` | tuteur |
| POST | `/api/v1/auth/student/register` · `/student/verify-otp` · `/student/login` · `/student/otp/resend` | public |
| GET, PATCH, POST | `/api/v1/campus/me` · `/campus/requests` · `/{id}/accept` · `/{id}/decline` · `/{id}/cancel` · `/{id}/proofs` · `/campus/payment-methods` | étudiant |
| GET | `/api/v1/campus/tutor/requests` | tuteur |
| GET, POST | `/api/v1/tutoring-ai/study` · `/study/status` | élève (avec accord parental), étudiant |
| GET, PUT | `/api/v1/tutoring-ai/parent/learners/{id}/consent` | parent |
| POST | `/api/v1/tutoring-ai/copilot/sessions/{id}/draft-report` · `/copilot/exercises` | tuteur |

## Modules futurs

Les 30 modules du socle sont livrés (lots 1 à 7). Les modules futurs (F01 à F14 du doc d'architecture : SMS, appli native, nouvelles villes, marketplace de contenus…) se lancent quand leur déclencheur apparaît.
