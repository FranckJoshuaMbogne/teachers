# Charte graphique Teachers (lot 8)

Inspiration : affiche « Jeu concours » de Makeda (fond clair, encre presque noire, vert forêt, accent citron,
titres en capitales grasses italiques, carte « ticket » sombre, étapes numérotées avec filet vert).
On reprend l'ambiance, **pas** les logos ni les éléments de la marque Makeda.

Le bleu des lots 1 à 7 est abandonné (trop « collège »).

## Couleurs de marque

| Rôle | Nom | Valeur | Usage |
| --- | --- | --- | --- |
| Encre | `--ink` | `#0E1726` | Textes, barre du haut, cartes « ticket », bulles de l'utilisateur |
| Vert forêt | `--forest` | `#1F5E3B` | Boutons principaux, liens, focus |
| Citron | `--lime` | `#8CC63F` | Accent : logo, étiquettes, filets, bouton « Besoin d'aide ? », chiffres clés sur fond encre |
| Papier | `--paper` | `#EEF1EE` | Fond des pages |
| Carte | `--card` | `#FFFFFF` | Cartes |
| Filet | `--line` | `#DCE2DD` | Bordures |
| Gris texte | `--muted` | `#5A6472` | Textes secondaires |
| Alerte | `--red` | `#D93636` | Erreurs, retards |

## Typographie

- **Titres** : Archivo Black Italic (900 italique), interlettrage serré, en capitales pour les étiquettes et le logo.
- **Texte** : Inter 400 / 600 / 700.
- Les polices sont embarquées (paquets `@fontsource`) et mises en cache : elles marchent hors connexion.

## Composants

- **Étiquette** (`.kicker`, `.tag.lime`) : bloc citron, texte encre, capitales italiques — comme « JEU ».
- **Carte ticket** (`.id-card`, `.code-card`) : fond encre, encoches rondes à gauche et à droite, chiffre clé en couleur.
- **Raccourcis** (`.quick`, `.role-card`) : carte blanche, filet de couleur à gauche — comme les étapes numérotées.
- **Bouton principal** : fond `--accent`, coins 12 px, gras. **Secondaire** : contour 1,5 px.
- **Barre du haut** : encre ; logo « T » citron + TEACHERS en capitales italiques.

## Ambiance par matière (espace élève)

L'espace élève prend la couleur de la matière **en cours** (cours démarré) ou, à défaut, du **prochain cours du jour**,
puis du dernier cours de la journée. Hors jour de cours : charte de base (encre / citron).
La couleur habille la barre du haut, le bandeau « MATIÈRE · EN COURS » (point qui pulse), une grande carte d'accueil,
les boutons, les liens et un léger voile sur le fond. Vérification toutes les minutes et au retour sur l'appli ;
la barre de couleur du téléphone suit (`theme-color`).

Sur les couleurs très claires (blanc, citron, jaune), les boutons et liens restent en encre pour rester lisibles.

| Matière | Couleur | Texte |
| --- | --- | --- |
| Mathématiques | `#1FA34A` vert | blanc |
| Further Mathematics | `#0E7A37` | blanc |
| SVT / Biology | `#C9E83A` vert citron | encre |
| Sciences (primaire) | `#7ED957` | encre |
| Physique | `#2F6BFF` bleu électrique | blanc |
| Chimie | `#8B5CF6` violet | blanc |
| Informatique | `#00D1C1` turquoise | encre |
| TIC / ICT | `#14B8A6` | blanc |
| Littérature | `#FFFFFF` blanc | encre |
| Lecture et écriture | `#FFB3D1` rose | encre |
| Philosophie | `#0E1726` encre | blanc |
| Logic | `#3B4252` | blanc |
| Français | `#FF7A1A` orange | encre |
| Anglais | `#FF4D6D` corail | blanc |
| Espagnol | `#FFC529` jaune | encre |
| Allemand | `#E11D48` | blanc |
| Chinois | `#D7263D` rouge | blanc |
| Latin | `#B08D57` | encre |
| Économie | `#D4A017` or | encre |
| Comptabilité | `#0EA5E9` | blanc |
| Gestion | `#F59E0B` | encre |
| Électrotechnique | `#FACC15` | encre |
| Construction mécanique | `#64748B` | blanc |
| Génie civil | `#C2410C` | blanc |
| Dessin technique | `#475569` | blanc |
| Langues et cultures nationales | `#9A3412` terre cuite | blanc |

Les couleurs se changent dans l'admin : **Référentiel › Matières** (colonnes « couleur » et « couleur du texte »,
avec aperçu).

Les espaces parent, tuteur et étudiant gardent la charte de base, plus sobre.
