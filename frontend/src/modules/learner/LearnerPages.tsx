import { useEffect, useState } from "react";

import { Link } from "react-router-dom";

import { HelpButton, Shell } from "../../components/ui";
import { api, LearnerDiagnostic } from "../../lib/api";
import { NextSessionCard, SessionList } from "../calendar/CalendarPages";
import { TodayCodes } from "../calendar/SessionActions";
import { ScoreBars } from "../diagnostics/DiagnosticPages";

interface AvailableTest {
  subject_id: number;
  subject: string;
  last_score_pct: number | null;
  in_progress: boolean;
  available: boolean;
}

interface LearnerMe {
  first_name: string;
  last_name: string;
  matricule: string;
  level: string;
  series: string | null;
  subjects: string[];
  tutors: { subject: string; tutor: string }[];
}

export function LearnerHome() {
  const [me, setMe] = useState<LearnerMe | null>(null);
  const [diag, setDiag] = useState<LearnerDiagnostic | null>(null);
  const [tests, setTests] = useState<AvailableTest[]>([]);
  useEffect(() => {
    api<LearnerMe>("/learner/me").then(setMe).catch(() => {});
    api<LearnerDiagnostic>("/diagnostics/me").then(setDiag).catch(() => {});
    api<AvailableTest[]>("/diagnostics/tests").then(setTests).catch(() => {});
  }, []);

  return (
    <Shell title={me ? `Salut ${me.first_name} !` : "Mon espace"}>
      {me && (
        <>
          <TodayCodes who="learner" />
          <div className="card id-card">
            <span className="muted small">Matricule</span>
            <strong>{me.matricule}</strong>
            <span>
              {me.level}
              {me.series ? ` · série ${me.series}` : ""}
            </span>
          </div>

          <LevelCard tests={tests} diag={diag} />

          <div className="quick-links">
            <Link to="/eleve/documents" className="card quick">Docs & notes</Link>
            <Link to="/eleve/assistant" className="card quick">Assistant</Link>
            <Link to="/concours" className="card quick">Concours</Link>
          </div>

          <section>
            <h2>Mes matières et mes tuteurs</h2>
            <ul className="list">
              {me.subjects.map((s) => {
                const t = me.tutors.find((x) => x.subject === s);
                return (
                  <li key={s} className="card subject-row">
                    <strong>{s}</strong>
                    <span className="muted">{t ? t.tutor : "Tuteur bientôt affecté"}</span>
                  </li>
                );
              })}
              {me.subjects.length === 0 && <p className="muted">Tes matières seront bientôt ajoutées.</p>}
            </ul>
          </section>


          <section>
            <h2>Prochain cours</h2>
            <NextSessionCard who="learner" />
          </section>

          <section>
            <h2>Mon calendrier</h2>
            <SessionList days={14} compact />
          </section>
        </>
      )}
      <HelpButton />
    </Shell>
  );
}


/** Carte « Mon niveau » : le test à passer en premier, puis le diagnostic par matière. */
function LevelCard({ tests, diag }: { tests: AvailableTest[]; diag: LearnerDiagnostic | null }) {
  const todo = tests.find((t) => t.available && (t.in_progress || t.last_score_pct === null));
  const hasProfile = !!diag && diag.profile.length > 0;
  return (
    <section className="card level-card">
      <span className="kicker">Mon niveau</span>
      {todo ? (
        <>
          <h2>{todo.in_progress ? `Termine ton test de ${todo.subject}` : `Passe ton test de ${todo.subject}`}</h2>
          <p className="small">10 à 15 questions, environ 15 minutes. Ton tuteur s'en sert pour préparer tes cours.</p>
          <Link className="primary big-cta" to={`/eleve/test/${todo.subject_id}`}>
            {todo.in_progress ? "Reprendre le test" : "Passer mon test"} →
          </Link>
        </>
      ) : !hasProfile ? (
        <p className="small">Ton test de niveau arrive bientôt : l'équipe Teachers prépare les questions de ta classe.</p>
      ) : null}
      {hasProfile && <ScoreBars rows={diag!.profile} />}
      {tests.length > 0 && (
        <ul className="test-list">
          {tests.map((t) => (
            <li key={t.subject_id}>
              <span>{t.subject}</span>
              {!t.available ? (
                <span className="small muted">bientôt</span>
              ) : (
                <Link className="link" to={`/eleve/test/${t.subject_id}`}>
                  {t.in_progress ? "Reprendre" : t.last_score_pct === null ? "Commencer" : `${t.last_score_pct} % · refaire`}
                </Link>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
