"""Base de connaissances de départ de l'assistant Direction (modifiable dans l'admin)."""
from django.core.management.base import BaseCommand

from apps.assistant.models import KnowledgeArticle

ARTICLES = [
    ("Quand suis-je payé ?", "paiement, payé, virement, solde, argent, versement",
     "Votre compte est crédité dès que l'administration valide le paiement d'une famille : vous recevez votre "
     "pourcentage du montant reçu (70 % par défaut, parfois différent selon la famille). Le solde est visible dans "
     "« Mon solde ». Les versements sont faits par l'administration ; l'historique y apparaît."),
    ("Une famille n'a pas payé", "retard, impayé, payer, relancer, rappel, famille",
     "Les familles paient le mois au plus tard le 5 du mois suivant. Elles peuvent demander une dérogation de 5, 10 "
     "ou 15 jours ; après, une amende de 25 % s'applique. Votre tableau de bord liste les familles en retard : "
     "rappelez-leur poliment le paiement lors de votre passage au domicile. Vous n'avez pas à encaisser d'argent."),
    ("Démarrer une séance (code à 4 chiffres)", "code, otp, démarrer, commencer, séance, élève",
     "Au début du cours, demandez à l'élève le code à 4 chiffres affiché dans son espace (le parent le voit aussi). "
     "Saisissez-le dans « Démarrer ». Le démarrage est possible 30 minutes avant l'heure. Sans réseau, l'application "
     "garde le démarrage et l'envoie dès le retour de la connexion."),
    ("Terminer une séance et compte rendu", "terminer, fin, compte rendu, rapport, participation, devoirs",
     "À la fin, appuyez sur « Terminer » et remplissez le compte rendu : notions vues, exercices, participation, "
     "devoirs et recommandation. Le parent le reçoit et confirme la séance (ou elle est confirmée d'office après 24 h)."),
    ("L'élève a oublié son PIN", "pin, oublié, mot de passe, connexion, élève, matricule",
     "Dans « Mes élèves », appuyez sur « Nouveau PIN » pour l'élève : un nouveau PIN s'affiche une seule fois, "
     "donnez-le à l'élève. L'ancien ne fonctionne plus."),
    ("J'ai oublié mon PIN", "pin, oublié, tuteur, connexion, bloqué",
     "Seule l'administration peut réinitialiser le PIN d'un tuteur. Votre question est transmise à la direction "
     "quand vous le demandez ; un nouveau PIN vous sera communiqué."),
    ("Annuler ou déplacer un cours", "annuler, déplacer, reporter, absence, empêchement, malade",
     "Vous pouvez annuler ou déplacer une séance depuis le calendrier en indiquant le motif ; la famille est "
     "prévenue. Prévenez le plus tôt possible. Les annulations répétées sont suivies par la direction."),
    ("Cours en ligne", "en ligne, meet, visio, distance, google meet, fireflies",
     "Le cours en ligne n'a lieu qu'en cas d'empêchement grave signalé par le parent. L'administration ajoute le lien "
     "Google Meet à la séance ; un agent de compte rendu rejoint le cours et envoie un résumé à la direction, au "
     "parent et au tuteur."),
    ("Contacts avec les familles", "numéro, téléphone, contact, parent, appeler",
     "Les familles n'ont pas votre numéro et vous n'avez pas le leur : tout passe par la plateforme et le numéro de "
     "service. Ne communiquez pas votre numéro personnel."),
    ("Évaluations à domicile et documents", "évaluation, note, pdf, épreuve, document, corrigé",
     "Dans « Évaluations & PDF », programmez une évaluation (chapitres, barème) puis notez-la avec la réussite par "
     "chapitre. Déposez vos épreuves en PDF pour vos élèves ; un corrigé peut être publié à une date choisie."),
    ("Groupes de discussion", "groupe, discussion, matière, quartier, collègues",
     "Les groupes par matière et par quartier sont créés automatiquement. Rejoignez-les depuis « Groupes ». "
     "L'administration y publie les annonces."),
    ("Mes disponibilités", "disponibilité, horaire, planning, créneau, emploi du temps",
     "Mettez à jour vos disponibilités dans « Mes disponibilités » : elles servent à vous proposer de nouveaux élèves "
     "et à vérifier les créneaux."),
]


class Command(BaseCommand):
    help = "Crée la base de connaissances de départ de l'assistant Direction."

    def handle(self, *args, **options):
        n = 0
        for title, kw, body in ARTICLES:
            _, created = KnowledgeArticle.objects.get_or_create(title=title, defaults={"keywords": kw, "body": body})
            n += created
        self.stdout.write(f"Base de connaissances : {n} article(s) ajouté(s).")
