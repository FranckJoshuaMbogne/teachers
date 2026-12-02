import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { DemoRibbon } from "../../components/DemoRibbon";
import { api, formatXaf } from "../../lib/api";
import { loadSession } from "../../lib/session";
import { InstallSection } from "../install/InstallSection";

interface Offer {
  code: string;
  name: string;
  kind_label: string;
  summary: string;
  prices: { monthly_price_xaf: number }[];
}

const HOME_BY_ROLE: Record<string, string> = { parent: "/parent", learner: "/eleve", tutor: "/tuteur", student: "/etudiant" };

const STEPS = [
  { n: "01", title: "Inscrivez vos enfants", text: "Classe, matières, quartier et disponibilités. Deux minutes depuis votre téléphone." },
  { n: "02", title: "On évalue le niveau", text: "Votre enfant passe un test dans l'appli : on sait d'où il part, matière par matière." },
  { n: "03", title: "Le bon tuteur arrive", text: "Un tuteur vérifié, proche de chez vous, qui maîtrise la matière et la classe. Les cours démarrent." },
];

const PROOFS = [
  { tag: "Présence", title: "Code de début de cours", text: "Le cours ne démarre qu'avec le code affiché chez vous : vous savez qu'il a eu lieu, à quelle heure, combien de temps." },
  { tag: "Contenu", title: "Compte rendu à chaque séance", text: "Chapitres vus, exercices, devoirs, participation. Vous validez, ou vous signalez un problème." },
  { tag: "Progrès", title: "Évaluations et bilan du mois", text: "Devoirs surveillés à la maison, notes, courbe de progression et rapport PDF chaque mois." },
  { tag: "Continuité", title: "Jamais sans cours", text: "Tuteur malade ou en examen ? Un remplaçant validé prend le relais et vous êtes prévenu." },
  { tag: "Paiement", title: "Mobile Money, reçu immédiat", text: "Orange Money ou MTN MoMo, facture mensuelle claire, reçu PDF dès la validation." },
  { tag: "Confiance", title: "Numéros protégés", text: "Vous échangez dans l'appli. Ni vos numéros ni ceux des tuteurs ne circulent." },
];

const AUDIENCES = [
  { who: "Parents", text: "Inscrire, suivre et payer les cours de vos enfants, de la SIL à la Terminale.", to: "/parent/inscription", cta: "Inscrire mon enfant" },
  { who: "Élèves", text: "Ton espace aux couleurs de ta matière : tes cours, tes documents, ton assistant de révision.", to: "/eleve/connexion", cta: "Mon espace" },
  { who: "Étudiants", text: "Prépa concours, soutien universitaire, mémoire : alertes sur les dates et plan de révision.", to: "/etudiant/connexion", cta: "Section université" },
  { who: "Tuteurs", text: "Des élèves près de chez vous, un planning clair, un paiement suivi chaque mois.", to: "/devenir-tuteur", cta: "Devenir tuteur" },
];

const FAQ = [
  { q: "Comment choisissez-vous les tuteurs ?", a: "Dossier, pièces et diplômes vérifiés, entretien, test dans chaque matière proposée, puis validation par la direction. Les avis des familles sont suivis en continu." },
  { q: "Et si le tuteur ne convient pas ?", a: "Dites-le dans l'appli. La direction peut confier le suivi à un autre tuteur, avec les mêmes créneaux." },
  { q: "Comment je sais que le cours a vraiment eu lieu ?", a: "Le tuteur démarre la séance avec le code affiché chez vous et la termine avec un compte rendu. Vous voyez l'heure d'arrivée, la durée et le contenu." },
  { q: "Combien ça coûte ?", a: "Le prix dépend de la classe et du nombre de séances par semaine. Les formules sont affichées sur la page Offres ; vous payez au mois par Mobile Money." },
  { q: "Faut-il télécharger une application ?", a: "Non : Teachers s'ouvre dans le navigateur. Vous pouvez l'installer sur l'écran d'accueil en deux gestes, elle fonctionne alors comme une appli." },
];

export function LandingPage() {
  const session = loadSession();
  const [offers, setOffers] = useState<Offer[]>([]);
  useEffect(() => void api<Offer[]>("/catalog/offers").then((o) => setOffers(o.slice(0, 3))).catch(() => {}), []);
  const start = session ? HOME_BY_ROLE[session.role] ?? "/commencer" : "/commencer";

  return (
    <div className="landing">
      <header className="lp-nav">
        <Link to="/" className="brand"><span className="brand-mark">T</span> Teachers</Link>
        <nav>
          <a href="#comment">Comment ça marche</a>
          <Link to="/offres">Offres</Link>
          <Link to="/devenir-tuteur">Devenir tuteur</Link>
        </nav>
        <Link to={start} className="lp-btn small">{session ? "Mon espace" : "Se connecter"}</Link>
      </header>
      <DemoRibbon />

      <section className="lp-hero">
        <div className="lp-wrap lp-hero-grid">
          <div>
            <span className="lp-tag">Cours à domicile · SIL → Terminale</span>
            <h1>Le bon tuteur à la maison. <em>Et la preuve de chaque cours.</em></h1>
            <p className="lp-sub">Teachers trouve un tuteur vérifié près de chez vous, puis vous montre tout : l'arrivée, le contenu de la séance, les notes et les progrès de votre enfant.</p>
            <div className="lp-ctas">
              <Link to={start} className="lp-btn lime">Commencer →</Link>
              <Link to="/offres" className="lp-btn ghost">Voir les offres</Link>
            </div>
            <p className="lp-note">Francophone et anglophone · Mobile Money · Douala et Yaoundé</p>
          </div>
          <div className="lp-visual" aria-hidden="true">
            <div className="lp-ticket">
              <span className="lp-k">Code de début</span>
              <strong>4 8 2 1</strong>
              <span className="lp-m">Mathématiques · 16:00</span>
            </div>
            <div className="lp-card lp-c1">
              <span className="lp-dot" /> <b>Paul est arrivé</b>
              <span className="lp-m">Cours démarré à 16:02</span>
            </div>
            <div className="lp-card lp-c2">
              <b>Compte rendu</b>
              <span className="lp-m">Fractions : simplification et comparaison</span>
              <span className="lp-bar"><i style={{ width: "80%" }} /></span>
              <span className="lp-m">Participation 4/5 · devoirs : ex. 3 à 7</span>
            </div>
          </div>
        </div>
      </section>

      <section className="lp-why">
        <div className="lp-wrap">
          <span className="lp-tag dark">Pourquoi Teachers</span>
          <h2>Payer des répétiteurs sans savoir ce qui se passe, c'est fini.</h2>
          <div className="lp-cols">
            <p>Le répétiteur est-il venu ? Combien de temps est-il resté ? L'enfant progresse-t-il vraiment ? La plupart des parents n'ont aucun moyen de le savoir, et le découvrent au bulletin.</p>
            <p>Nous avons construit Teachers pour que chaque séance laisse une trace : un code au début, un compte rendu à la fin, des évaluations régulières. Les tuteurs sont recrutés et suivis par notre équipe, pas trouvés au hasard.</p>
          </div>
        </div>
      </section>

      <section className="lp-steps" id="comment">
        <div className="lp-wrap">
          <span className="lp-tag dark">Comment ça marche</span>
          <h2>Trois étapes, et les cours commencent.</h2>
          <ol className="lp-step-list">
            {STEPS.map((s) => (
              <li key={s.n}><span className="lp-n">{s.n}</span><div><h3>{s.title}</h3><p>{s.text}</p></div></li>
            ))}
          </ol>
        </div>
      </section>

      <section className="lp-proofs">
        <div className="lp-wrap">
          <span className="lp-tag">Ce que vous voyez</span>
          <h2>Tout le suivi, dans votre téléphone.</h2>
          <div className="lp-grid">
            {PROOFS.map((p) => (
              <article key={p.title} className="lp-proof"><span className="lp-k">{p.tag}</span><h3>{p.title}</h3><p>{p.text}</p></article>
            ))}
          </div>
        </div>
      </section>

      <section className="lp-learner">
        <div className="lp-wrap lp-learner-grid">
          <div>
            <span className="lp-tag dark">Côté élève</span>
            <h2>Un espace qui lui ressemble.</h2>
            <p>L'espace de l'élève prend la couleur de la matière du jour. Il y trouve ses épreuves, ses notes, son test de niveau et un assistant de révision qui explique pas à pas.</p>
          </div>
          <div className="lp-swatches" aria-hidden="true">
            {[["Maths", "#1FA34A", "#fff"], ["SVT", "#C9E83A", "#0E1726"], ["Physique", "#2F6BFF", "#fff"], ["Français", "#FF7A1A", "#0E1726"], ["Anglais", "#FF4D6D", "#fff"], ["Littérature", "#FFFFFF", "#0E1726"]].map(([n, bg, fg]) => (
              <span key={n} style={{ background: bg, color: fg }}>{n}</span>
            ))}
          </div>
        </div>
      </section>

      {offers.length > 0 && (
        <section className="lp-offers">
          <div className="lp-wrap">
            <span className="lp-tag dark">Offres</span>
            <h2>Des formules au mois, sans surprise.</h2>
            <div className="lp-grid three">
              {offers.map((o) => {
                const min = o.prices.length ? Math.min(...o.prices.map((p) => p.monthly_price_xaf)) : null;
                return (
                  <article key={o.code} className="lp-offer">
                    <span className="lp-k">{o.kind_label}</span>
                    <h3>{o.name}</h3>
                    <p>{o.summary}</p>
                    <strong>{min ? `À partir de ${formatXaf(min)} / mois` : "Tarif après diagnostic"}</strong>
                  </article>
                );
              })}
            </div>
            <Link to="/offres" className="lp-more">Toutes les offres →</Link>
          </div>
        </section>
      )}

      <section className="lp-audiences">
        <div className="lp-wrap">
          <span className="lp-tag dark">Pour qui</span>
          <h2>Une plateforme, quatre portes d'entrée.</h2>
          <div className="lp-grid four">
            {AUDIENCES.map((a) => (
              <Link key={a.who} to={a.to} className="lp-aud"><h3>{a.who}</h3><p>{a.text}</p><span>{a.cta} →</span></Link>
            ))}
          </div>
        </div>
      </section>

      <section className="lp-faq">
        <div className="lp-wrap narrow">
          <span className="lp-tag dark">Questions fréquentes</span>
          <h2>Ce que les parents nous demandent.</h2>
          {FAQ.map((f) => (
            <details key={f.q}><summary>{f.q}</summary><p>{f.a}</p></details>
          ))}
        </div>
      </section>

      <section className="lp-final">
        <div className="lp-wrap">
          <h2>Prêt à commencer ?</h2>
          <p>Inscription gratuite. Vous ne payez qu'une fois le tuteur affecté.</p>
          <Link to={start} className="lp-btn lime">Commencer →</Link>
        </div>
      </section>

      <section className="lp-wrap narrow lp-install"><InstallSection /></section>

      <footer className="lp-foot">
        <div className="lp-wrap">
          <Link to="/" className="brand"><span className="brand-mark">T</span> Teachers</Link>
          <nav>
            <Link to="/offres">Offres</Link>
            <Link to="/devenir-tuteur">Devenir tuteur</Link>
            <Link to="/commencer">Se connecter</Link>
            <Link to="/installer">Installer l'appli</Link>
          </nav>
          <span className="lp-m">© {new Date().getFullYear()} Teachers · Cameroun</span>
        </div>
      </footer>
    </div>
  );
}
