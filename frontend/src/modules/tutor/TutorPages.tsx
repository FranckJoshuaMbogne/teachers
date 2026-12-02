import { useEffect, useState } from "react";

import { ErrorNote, PinReveal, Shell } from "../../components/ui";
import { api, ApiError } from "../../lib/api";
import { Link } from "react-router-dom";

import { OverdueFamilies } from "../billing/BillingPages";
import { SessionList } from "../calendar/CalendarPages";
import { Application, ApplicationPanel } from "../recruitment/RecruitmentPages";

interface TutorMe {
  first_name: string;
  validation_status: string;
  default_share_percent: number;
}

interface TutorLearner {
  id: number;
  first_name: string;
  last_name: string;
  matricule: string;
  level: string;
  subjects: string[];
  neighborhood: string | null;
  parent_suspended: boolean;
}

export function TutorHome() {
  const [me, setMe] = useState<TutorMe | null>(null);
  const [learners, setLearners] = useState<TutorLearner[]>([]);
  const [reveal, setReveal] = useState<{ matricule: string; pin: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [app, setApp] = useState<Application | null>(null);

  useEffect(() => {
    api<Application>("/recruitment/me").then(setApp).catch(() => {});
    api<TutorMe>("/tutor/me").then(setMe).catch(() => {});
    api<TutorLearner[]>("/tutor/learners").then(setLearners).catch(() => {});
  }, []);

  const resetPin = async (lr: TutorLearner) => {
    if (!window.confirm(`Générer un nouveau PIN pour ${lr.first_name} ? L'ancien ne marchera plus.`)) return;
    setError(null);
    try {
      setReveal(await api<{ matricule: string; pin: string }>(`/tutor/learners/${lr.id}/reset-pin`, "POST", {}));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Erreur.");
    }
  };

  return (
    <Shell title={me ? `Bonjour ${me.first_name}` : "Espace tuteur"}>
      {me && me.validation_status !== "validated" && app && <ApplicationPanel app={app} onChange={setApp} />}
      {app?.probation_until && (
        <p className="notice">Période probatoire jusqu'au {new Date(app.probation_until).toLocaleDateString("fr-FR")}.</p>
      )}
      {me?.validation_status === "validated" && (
        <div className="quick-links">
          <Link to="/tuteur/solde" className="card quick">Mon solde</Link>
          <Link to="/tuteur/messages" className="card quick">Messages</Link>
          <Link to="/tuteur/groupes" className="card quick">Groupes</Link>
          <Link to="/tuteur/absences" className="card quick">Mes absences</Link>
          <Link to="/tuteur/suivi" className="card quick">Évaluations & PDF</Link>
          <Link to="/tuteur/direction" className="card quick">Assistant Direction</Link>
          <Link to="/tuteur/etudiants" className="card quick">Missions étudiantes</Link>
        </div>
      )}
      {me?.validation_status === "validated" && <OverdueFamilies />}
      {me?.validation_status === "validated" && (
        <section>
          <div className="section-head">
            <h2>Mon planning</h2>
            <Link to="/tuteur/disponibilites" className="small">Mes disponibilités →</Link>
          </div>
          <SessionList days={14} />
        </section>
      )}
      {me?.validation_status === "validated" && (
      <section>
        <h2>Mes élèves</h2>
        <ErrorNote message={error} />
        {learners.length === 0 && <p className="muted">Aucun élève affecté pour l'instant.</p>}
        <ul className="list">
          {learners.map((lr) => (
            <li key={lr.id} className="card learner">
              <div>
                <strong>
                  {lr.first_name} {lr.last_name}
                </strong>
                <span className="muted">
                  {lr.level} · {lr.neighborhood ?? "quartier à préciser"}
                </span>
              </div>
              <p className="small">{lr.subjects.join(", ")}</p>
              {lr.parent_suspended && <p className="small error">Accès suspendu par l'administration : séances en pause.</p>}
              <button className="secondary small-btn" onClick={() => resetPin(lr)}>
                Réinitialiser le PIN
              </button>
            </li>
          ))}
        </ul>
      </section>
      )}
      {reveal && <PinReveal {...reveal} onClose={() => setReveal(null)} />}
    </Shell>
  );
}
