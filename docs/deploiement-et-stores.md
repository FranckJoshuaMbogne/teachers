# Hébergement, nom de domaine et publication sur les stores

## 1. Hébergement recommandé

Teachers = Django + PostgreSQL + Redis + Celery (worker et beat) + PWA statique + fichiers privés.

**Choix recommandé : un serveur VPS en Europe (France ou Allemagne)**, le plus proche du Cameroun avec un bon réseau,
où tout tourne avec Docker Compose. Exemples : OVHcloud (Gravelines / Paris), Hetzner (Falkenstein / Nuremberg),
Scaleway (Paris). Démarrage : 4 vCPU / 8 Go de RAM suffisent pour plusieurs milliers de familles.

Sur le serveur :
- Caddy (HTTPS automatique Let's Encrypt) → PWA (fichiers statiques) + `/api` et `/admin` vers Django (gunicorn)
- PostgreSQL, Redis, worker Celery, Celery beat
- Sauvegarde quotidienne chiffrée de la base et de `private_media` vers un stockage objet (autre fournisseur)
- E-mails transactionnels : un service SMTP (Brevo, Mailjet, Amazon SES…) avec SPF / DKIM / DMARC sur le domaine

Alternative sans administration système : une plateforme gérée (Render, Railway, Fly.io…) avec base PostgreSQL
gérée ; plus simple, plus cher, et Celery beat demande un service dédié.

## 2. Nom de domaine

- Un `.com` (ex. `teachers-cm.com`) ou le `.cm` (géré par l'ANTIC, via un registraire agréé). Vérifier la disponibilité.
- Sous-domaines : `app.` (la PWA), `api.` (facultatif), `admin` reste sur le même domaine derrière MFA.
- Adresse e-mail sur le domaine (ex. `contact@…`) : exigée par Apple pour un compte organisation.
- `.well-known/assetlinks.json` (Android) servi par le domaine de la PWA : nécessaire pour Google Play (étape 3).

## 3. Google Play (application « TWA » qui ouvre la PWA en plein écran)

1. **Mettre la PWA en ligne** sur le domaine en HTTPS (Lighthouse « installable » au vert).
2. **Créer le compte Play Console** (25 USD une fois) : compte *Organisation* (avec numéro D-U-N-S) recommandé.
   Un compte *Personnel* créé aujourd'hui doit d'abord faire un test fermé avec 12 testeurs pendant 14 jours.
3. **Générer l'appli Android** avec Bubblewrap (`npm i -g @bubblewrap/cli`, puis
   `bubblewrap init --manifest=https://VOTRE-DOMAINE/manifest.webmanifest` et `bubblewrap build`) ou avec PWABuilder.
   Nom de paquet proposé : `cm.teachers.app`. **Garder précieusement la clé de signature** (sans elle, plus de mises à jour).
4. **Créer l'application** dans Play Console, catégorie Éducation, et téléverser le fichier `.aab` en *test interne*.
5. **Digital Asset Links** : copier l'empreinte SHA-256 de « Signature d'application » (Play Console › Intégrité de
   l'application) dans `frontend/public/.well-known/assetlinks.json`, redéployer. Sans ça, une barre d'adresse s'affiche.
6. **Fiche Play Store** : icône 512, bannière 1024×500, au moins 2 captures téléphone, description courte et longue,
   **politique de confidentialité** (URL publique), questionnaire « Sécurité des données », classification du contenu,
   public cible (la plateforme concerne des mineurs : déclarer les tranches d'âge et respecter la politique « Familles »).
7. **Paiements** : les cours sont des services réalisés à domicile → pas de facturation Google Play obligatoire ;
   le paiement Mobile Money hors appli reste possible.
8. **Test fermé** (compte personnel : 12 testeurs, 14 jours) → demande d'accès production → examen (quelques jours) → publication.

## 4. App Store (plus tard)

- Apple Developer Program : 99 USD par an ; compte organisation = D-U-N-S + site web + e-mail sur le domaine.
- Une simple coquille web est souvent refusée (règle 4.2 « fonctionnalité minimale ») : prévoir une appli Capacitor
  avec de vraies fonctions natives (notifications push natives, partage, caméra pour les preuves de paiement).
- En attendant, l'installation depuis Safari (« Sur l'écran d'accueil ») fonctionne avec les notifications (iOS 16.4+).

## 5. Faut-il une entreprise ?

- Pour publier : non, un compte personnel suffit, mais le nom et l'adresse du développeur sont affichés publiquement,
  et Google impose le test fermé de 14 jours. Apple affiche le nom de la personne comme vendeur.
- Pour l'activité : oui, c'est recommandé — Teachers encaisse de l'argent des familles et rémunère des tuteurs.
  Une société (ex. SARL / SAS de droit OHADA, créée au Cameroun via le guichet de création d'entreprises) permet :
  compte organisation sur les deux stores (nom « Teachers » affiché), contrats tuteurs, comptes Mobile Money
  marchands, factures et reçus au nom de la société, et la déclaration des données personnelles.
- Ordre conseillé : créer la société → demander le D-U-N-S (gratuit, jusqu'à 30 jours) → domaine + e-mail pro →
  comptes Play / Apple organisation.
