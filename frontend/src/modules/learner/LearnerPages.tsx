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
            <h2>Mon niveau</h2>
            {diag && <ScoreBars rows={diag.profile} />}
          </section>

          {tests.length > 0 && (
            <section>
              <h2>Tests de niveau</h2>
              <ul className="list">
                {tests.map((t) => (
                  <li key={t.subject_id} className="card doc-row">
                    <span>
                      <strong>{t.subject}</strong>
                      {t.last_score_pct !== null && <span className="small muted"> · dernier score {t.last_score_pct} %</span>}
                    </span>
                    <Link className="secondary small-btn" to={`/eleve/test/${t.subject_id}`}>
                      {t.in_progress ? "Reprendre" : t.last_score_pct === null ? "Commencer" : "Refaire"}
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          )}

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
