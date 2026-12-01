/** CTA « Télécharger l'appli » : installe la PWA en attendant Google Play et l'App Store. */
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { Shell } from "../../components/ui";
import { canPrompt, isInstalled, onInstallChange, Platform, platform, promptInstall } from "../../lib/install";

const SHARE_ICON = (
  <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" style={{ verticalAlign: "-3px" }}>
    <path d="M12 3v12M7 8l5-5 5 5M5 12v8h14v-8" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
);

const STEPS: Record<Platform, { title: string; steps: (string | JSX.Element)[] }> = {
  android: {
    title: "Android (Chrome)",
    steps: [
      "Ouvrez Teachers dans Chrome.",
      <>Appuyez sur le menu <strong>⋮</strong> en haut à droite.</>,
      <>Choisissez <strong>« Installer l'application »</strong> (ou « Ajouter à l'écran d'accueil »).</>,
      "Confirmez : l'icône Teachers apparaît avec vos autres applis.",
    ],
  },
  ios: {
    title: "iPhone / iPad (Safari)",
    steps: [
      "Ouvrez Teachers dans Safari.",
      <>Appuyez sur le bouton Partager {SHARE_ICON} en bas de l'écran.</>,
      <>Faites défiler et choisissez <strong>« Sur l'écran d'accueil »</strong>.</>,
      <>Appuyez sur <strong>« Ajouter »</strong>. Ouvrez Teachers depuis l'icône pour recevoir les notifications.</>,
    ],
  },
  "ios-other": {
    title: "iPhone / iPad",
    steps: [
      "Copiez l'adresse de la page et ouvrez-la dans Safari (plus fiable pour l'installation).",
      <>Appuyez sur Partager {SHARE_ICON}, puis <strong>« Sur l'écran d'accueil »</strong>.</>,
      <>Appuyez sur <strong>« Ajouter »</strong>.</>,
    ],
  },
  desktop: {
    title: "Ordinateur (Chrome ou Edge)",
    steps: [
      <>Cliquez sur l'icône d'installation <strong>⊕</strong> à droite de la barre d'adresse.</>,
      <>Ou menu <strong>⋮</strong> › « Caster, enregistrer et partager » › <strong>« Installer Teachers »</strong>.</>,
      "Teachers s'ouvre dans sa propre fenêtre, comme un logiciel.",
    ],
  },
};

function useInstallState() {
  const [, force] = useState(0);
  useEffect(() => {
    const off = onInstallChange(() => force((n) => n + 1));
    return () => { off(); };
  }, []);
  return { installed: isInstalled(), prompt: canPrompt(), platform: platform() };
}

/** Bloc de la page d'accueil. */
export function InstallSection() {
  const { installed, prompt, platform: p } = useInstallState();
  const [showSteps, setShowSteps] = useState(false);
  const [done, setDone] = useState(false);
  if (installed) return null;

  const download = async () => {
    if (prompt && (await promptInstall())) {
      setDone(true);
      return;
    }
    setShowSteps(true);
  };

  return (
    <section className="install card" id="telecharger">
      <span className="kicker">Appli</span>
      <h2 className="display">Teachers dans votre poche</h2>
      <p className="small">Gratuit, léger (moins de 1 Mo), marche avec un petit réseau. Notifications de début et fin de cours.</p>
      {done ? (
        <p className="notice">C'est installé ! Retrouvez Teachers sur votre écran d'accueil.</p>
      ) : (
        <button className="primary block install-cta" onClick={download}>⬇ Télécharger l'appli</button>
      )}
      {showSteps && <InstallSteps platform={p} />}
      {!showSteps && !done && (
        <button className="link small" onClick={() => setShowSteps(true)}>Voir les étapes d'installation</button>
      )}
      <div className="stores">
        <span className="store soon"><strong>Google Play</strong><small>bientôt</small></span>
        <span className="store soon"><strong>App Store</strong><small>bientôt</small></span>
      </div>
      <Link to="/installer" className="small">Installer sur un autre appareil →</Link>
    </section>
  );
}

export function InstallSteps({ platform: p }: { platform: Platform }) {
  const s = STEPS[p];
  return (
    <div className="install-steps">
      <strong className="small">{s.title}</strong>
      <ol>
        {s.steps.map((step, i) => (
          <li key={i}><span className="num">{i + 1}</span><span>{step}</span></li>
        ))}
      </ol>
    </div>
  );
}

/** Page dédiée : toutes les plateformes (lien à partager par WhatsApp). */
export function InstallPage() {
  const current = platform();
  const order: Platform[] = [current, ...(["android", "ios", "desktop"] as Platform[]).filter((x) => x !== current && !(current === "ios-other" && x === "ios"))];
  const { installed, prompt } = useInstallState();
  return (
    <Shell title="Installer Teachers" onLogout={false}>
      <Link to="/" className="small">← Accueil</Link>
      {installed ? <p className="notice">Teachers est déjà installé sur cet appareil.</p>
        : prompt && <button className="primary block install-cta" onClick={() => promptInstall()}>⬇ Installer maintenant</button>}
      {order.map((p) => <InstallSteps key={p} platform={p} />)}
      <p className="small muted">Bientôt sur Google Play et l'App Store. Les comptes et les données restent les mêmes.</p>
    </Shell>
  );
}
