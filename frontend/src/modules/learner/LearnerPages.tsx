import { useEffect, useState } from "react";

import { HelpButton, Shell } from "../../components/ui";
import { api } from "../../lib/api";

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
  useEffect(() => void api<LearnerMe>("/learner/me").then(setMe).catch(() => {}), []);

  return (
    <Shell title={me ? `Salut ${me.first_name} !` : "Mon espace"}>
      {me && (
        <>
          <div className="card id-card">
            <span className="muted small">Matricule</span>
            <strong>{me.matricule}</strong>
            <span>
              {me.level}
              {me.series ? ` · série ${me.series}` : ""}
            </span>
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
            <div className="card placeholder">Ton calendrier, ton plan et tes scores par matière arrivent avec les prochains lots.</div>
          </section>
        </>
      )}
      <HelpButton />
    </Shell>
  );
}
