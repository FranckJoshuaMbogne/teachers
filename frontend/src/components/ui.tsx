import { ReactNode, useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";

import { api } from "../lib/api";
import { loadSession, saveSession } from "../lib/session";
import { applyMood, useLearnerMood } from "../lib/theme";
import { DemoRibbon } from "./DemoRibbon";
import { VerifyBanner } from "./VerifyBanner";
import { Bell } from "../modules/notifications/NotificationPages";

export function Shell({ title, children, onLogout = true }: { title: string; children: ReactNode; onLogout?: boolean }) {
  const navigate = useNavigate();
  const mood = useLearnerMood(onLogout && loadSession()?.role === "learner");
  const { pathname } = useLocation();
  return (
    <div className="shell">
      <header className="topbar">
        <Link to="/" className="brand">
          <span className="brand-mark">T</span> Teachers
        </Link>
        {onLogout && (
          <div className="topbar-actions">
            <Bell />
            <button
              className="link"
              onClick={() => {
                applyMood(null);
                saveSession(null);
                navigate("/");
              }}
            >
              Déconnexion
            </button>
          </div>
        )}
      </header>
      {mood && mood.state !== "none" && mood.subject && (
        <div className={`mood ${mood.state}`} role="status">
          <span className="dot" aria-hidden="true" />
          {mood.state === "live" ? `${mood.subject} · en cours` : `${mood.subject} aujourd'hui`}
          {mood.state === "today" && mood.starts_at && (
            <span className="when">{new Date(mood.starts_at).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" })}</span>
          )}
        </div>
      )}
      <DemoRibbon />
      {onLogout && <VerifyBanner />}
      <main className="content">
        <h1>{title}</h1>
        {pathname === "/eleve" && mood && mood.state !== "none" && mood.subject && (
          <div className={`mood-hero ${mood.state}`}>
            <span className="kicker">{mood.state === "live" ? "En cours" : "Aujourd'hui"}</span>
            <strong style={{ fontSize: mood.subject.length > 16 ? "1.45rem" : mood.subject.length > 10 ? "1.8rem" : undefined }}>{mood.subject}</strong>
            <span>
              {mood.state === "live"
                ? "Concentre-toi, ton tuteur est là."
                : `Cours à ${new Date(mood.starts_at!).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" })} — prépare tes affaires.`}
            </span>
          </div>
        )}
        {children}
      </main>
    </div>
  );
}

export function ErrorNote({ message }: { message: string | null }) {
  return message ? (
    <p className="error" role="alert">
      {message}
    </p>
  ) : null;
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <label className="field">
      <span>{label}</span>
      {children}
      {hint && <small>{hint}</small>}
    </label>
  );
}

/** Affiche un PIN une seule fois, avec l'avertissement de le noter. */
export function PinReveal({ matricule, pin, onClose }: { matricule: string; pin: string; onClose: () => void }) {
  return (
    <div className="overlay" role="dialog" aria-modal="true">
      <div className="sheet">
        <h2>Identifiants de connexion</h2>
        <p>Notez-les maintenant : le PIN ne sera plus affiché.</p>
        <dl className="credentials">
          <dt>Matricule</dt>
          <dd>{matricule}</dd>
          <dt>PIN</dt>
          <dd className="pin">{pin}</dd>
        </dl>
        <button className="primary" onClick={onClose}>
          C'est noté
        </button>
      </div>
    </div>
  );
}

/** Bouton flottant « Besoin d'aide ? » : seul le numéro du service est affiché, jamais celui d'un tuteur. */
export function HelpButton() {
  const [open, setOpen] = useState(false);
  const [service, setService] = useState<{ service_name: string; service_phone: string } | null>(null);

  useEffect(() => {
    if (open && !service) api<{ service_name: string; service_phone: string }>("/core/service").then(setService).catch(() => {});
  }, [open, service]);

  return (
    <>
      <button className="help-fab" onClick={() => setOpen(true)} aria-haspopup="dialog">
        Besoin d'aide ?
      </button>
      {open && (
        <div className="overlay" role="dialog" aria-modal="true" onClick={() => setOpen(false)}>
          <div className="sheet" onClick={(e) => e.stopPropagation()}>
            <h2>Besoin d'aide ?</h2>
            <p>Parle d'abord à ton tuteur pendant le cours. En cas d'urgence, appelle le service Teachers :</p>
            {service?.service_phone ? (
              <a className="primary call" href={`tel:${service.service_phone.replace(/\s/g, "")}`}>
                Appeler {service.service_phone}
              </a>
            ) : (
              <p className="muted">Numéro du service bientôt disponible.</p>
            )}
            <p className="muted small">L'assistant IA arrivera ici dans une prochaine version.</p>
            <button className="secondary" onClick={() => setOpen(false)}>
              Fermer
            </button>
          </div>
        </div>
      )}
    </>
  );
}
