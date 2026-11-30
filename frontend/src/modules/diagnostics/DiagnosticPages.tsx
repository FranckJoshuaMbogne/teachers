import { FormEvent, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { ErrorNote, Field, Shell } from "../../components/ui";
import { api, ApiError, Choice, LearnerDiagnostic, ProfileRow } from "../../lib/api";

const CONFIDENCE: Record<string, string> = { low: "confiance faible", medium: "confiance moyenne", high: "confiance élevée" };
const DAYS = [["mon", "Lun"], ["tue", "Mar"], ["wed", "Mer"], ["thu", "Jeu"], ["fri", "Ven"], ["sat", "Sam"], ["sun", "Dim"]];
const SLOTS = [["morning", "Matin"], ["afternoon", "Après-midi"], ["evening", "Soir"]];

export function ScoreBars({ rows }: { rows: ProfileRow[] }) {
  if (!rows.length) return <p className="muted">Aucune matière pour l'instant.</p>;
  return (
    <ul className="list">
      {rows.map((r) => (
        <li key={r.subject_id} className="card score">
          <div className="score-head">
            <strong>{r.subject}</strong>
            <span className="score-value">{r.score_pct === null ? "—" : `${r.score_pct} %`}</span>
          </div>
          <div className="bar" aria-hidden>
            <span style={{ width: `${r.score_pct ?? 0}%` }} className={r.score_pct === null ? "" : r.score_pct < 50 ? "low" : r.score_pct < 75 ? "mid" : "high"} />
          </div>
          {r.source && (
            <p className="small muted">
              {r.source === "test" ? "Test de niveau" : "Moyenne déclarée"} · {CONFIDENCE[r.confidence ?? "low"]}
            </p>
          )}
          {r.to_reinforce.length > 0 && <p className="small">À renforcer : {r.to_reinforce.join(", ")}</p>}
          {r.strengths.length > 0 && <p className="small">Points forts : {r.strengths.join(", ")}</p>}
          <p className="small reco">{r.recommendation}</p>
        </li>
      ))}
    </ul>
  );
}

function toggle<T>(list: T[], v: T) {
  return list.includes(v) ? list.filter((x) => x !== v) : [...list, v];
}

/** Espace parent : diagnostic d'un enfant (résultats + formulaire). */
export function ParentDiagnosticPage() {
  const { learnerId } = useParams();
  const [diag, setDiag] = useState<LearnerDiagnostic | null>(null);
  const [objectives, setObjectives] = useState<Choice[]>([]);
  const [editing, setEditing] = useState(false);

  const load = () => api<LearnerDiagnostic>(`/diagnostics/learners/${learnerId}`).then((d) => {
    setDiag(d);
    setEditing(!d.latest_form);
  });
  useEffect(() => {
    load();
    api<Choice[]>("/diagnostics/objectives").then(setObjectives);
  }, [learnerId]);

  if (!diag) return <Shell title="Diagnostic">{null}</Shell>;
  return (
    <Shell title={`Diagnostic de ${diag.first_name}`}>
      <Link to="/parent" className="small">← Retour</Link>
      <h2>Niveau par matière</h2>
      <ScoreBars rows={diag.profile} />
      <p className="small muted">Scores indicatifs pour orienter les cours : ce n'est pas un examen.</p>
      {editing ? (
        <DiagnosticForm diag={diag} objectives={objectives} onSaved={(d) => { setDiag(d); setEditing(false); }} />
      ) : (
        <button className="secondary" onClick={() => setEditing(true)} style={{ marginTop: "1rem" }}>Mettre à jour le diagnostic</button>
      )}
    </Shell>
  );
}

function DiagnosticForm({ diag, objectives, onSaved }: { diag: LearnerDiagnostic; objectives: Choice[]; onSaved: (d: LearnerDiagnostic) => void }) {
  const [obj, setObj] = useState<string[]>(diag.latest_form?.objectives ?? []);
  const [days, setDays] = useState<string[]>(diag.latest_form?.days ?? []);
  const [slots, setSlots] = useState<string[]>(diag.latest_form?.slots ?? []);
  const [spw, setSpw] = useState(String(diag.latest_form?.sessions_per_week ?? 2));
  const [rows, setRows] = useState(diag.profile.map((p) => ({ subject_id: p.subject_id, subject: p.subject, recent_average: "", feeling: 2, difficult_chapters: "" })));
  const [notes, setNotes] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const setRow = (i: number, patch: Partial<(typeof rows)[number]>) => setRows(rows.map((r, j) => (j === i ? { ...r, ...patch } : r)));

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const d = await api<LearnerDiagnostic>(`/diagnostics/learners/${diag.learner_id}`, "POST", {
        objectives: obj, days, slots, sessions_per_week: Number(spw), notes,
        subjects: rows.map((r) => ({ subject_id: r.subject_id, feeling: r.feeling, difficult_chapters: r.difficult_chapters,
          recent_average: r.recent_average === "" ? null : Number(r.recent_average.replace(",", ".")) })),
      });
      onSaved(d);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erreur.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="card form" style={{ marginTop: "1rem" }}>
      <h3>Questionnaire</h3>
      <fieldset className="chips">
        <legend>Objectifs</legend>
        {objectives.map((o) => (
          <button type="button" key={o.code} className={obj.includes(o.code) ? "chip on" : "chip"} onClick={() => setObj(toggle(obj, o.code))}>{o.label}</button>
        ))}
      </fieldset>
      {rows.map((r, i) => (
        <div key={r.subject_id} className="subject-block">
          <strong>{r.subject}</strong>
          <div className="row">
            <Field label="Moyenne récente /20"><input inputMode="decimal" value={r.recent_average} onChange={(e) => setRow(i, { recent_average: e.target.value })} /></Field>
            <Field label="Ressenti">
              <select value={r.feeling} onChange={(e) => setRow(i, { feeling: Number(e.target.value) })}>
                <option value={1}>En difficulté</option>
                <option value={2}>Moyen</option>
                <option value={3}>À l'aise</option>
              </select>
            </Field>
          </div>
          <Field label="Chapitres difficiles" hint="Séparés par des virgules."><input value={r.difficult_chapters} onChange={(e) => setRow(i, { difficult_chapters: e.target.value })} /></Field>
        </div>
      ))}
      <fieldset className="chips">
        <legend>Jours possibles</legend>
        {DAYS.map(([c, l]) => <button type="button" key={c} className={days.includes(c) ? "chip on" : "chip"} onClick={() => setDays(toggle(days, c))}>{l}</button>)}
      </fieldset>
      <fieldset className="chips">
        <legend>Moments</legend>
        {SLOTS.map(([c, l]) => <button type="button" key={c} className={slots.includes(c) ? "chip on" : "chip"} onClick={() => setSlots(toggle(slots, c))}>{l}</button>)}
      </fieldset>
      <Field label="Séances par semaine souhaitées">
        <select value={spw} onChange={(e) => setSpw(e.target.value)}>{[1, 2, 3, 4, 5].map((n) => <option key={n}>{n}</option>)}</select>
      </Field>
      <Field label="Autres informations (facultatif)"><textarea rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} /></Field>
      <ErrorNote message={error} />
      <button className="primary" disabled={busy || !obj.length}>Enregistrer le diagnostic</button>
    </form>
  );
}

interface TestQuestion { id: number; chapter: string; statement: string; choices: string[] }
interface TestResult { subject: string; score_pct: number; confidence: string; chapter_scores: Record<string, number>; recommendation: string }

/** Espace élève : passer un test de niveau. */
export function TakeTestPage() {
  const { subjectId } = useParams();
  const navigate = useNavigate();
  const [test, setTest] = useState<{ test_id: number; subject: string; questions: TestQuestion[] } | null>(null);
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [result, setResult] = useState<TestResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<{ test_id: number; subject: string; questions: TestQuestion[] }>(`/diagnostics/tests/${subjectId}/start`, "POST")
      .then(setTest).catch((e) => setError(e instanceof ApiError ? e.message : "Erreur."));
  }, [subjectId]);

  const submit = async () => {
    if (!test) return;
    try {
      setResult(await api<TestResult>(`/diagnostics/tests/run/${test.test_id}/submit`, "POST", { answers }));
      window.scrollTo(0, 0);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Erreur.");
    }
  };

  if (result)
    return (
      <Shell title={`Résultat — ${result.subject}`}>
        <div className="card result">
          <span className="big-score">{result.score_pct} %</span>
          <span className="small muted">{CONFIDENCE[result.confidence]}</span>
        </div>
        <h2>Par chapitre</h2>
        <ul className="list">
          {Object.entries(result.chapter_scores).map(([ch, v]) => (
            <li key={ch} className="card doc-row"><span>{ch}</span><strong>{v} %</strong></li>
          ))}
        </ul>
        <p className="reco card">{result.recommendation}</p>
        <button className="primary" onClick={() => navigate("/eleve")}>Retour à mon espace</button>
      </Shell>
    );

  const done = test ? Object.keys(answers).length : 0;
  return (
    <Shell title={test ? `Test — ${test.subject}` : "Test de niveau"}>
      <ErrorNote message={error} />
      {test && (
        <>
          <p className="muted">Réponds seul, sans calculatrice ni aide. Ce test sert à adapter tes cours ; ce n'est pas une note.</p>
          <ol className="questions">
            {test.questions.map((q, i) => (
              <li key={q.id} className="card">
                <span className="small muted">Question {i + 1} · {q.chapter}</span>
                <p className="statement">{q.statement}</p>
                {q.choices.map((c, k) => (
                  <label key={k} className={answers[q.id] === k ? "choice on" : "choice"}>
                    <input type="radio" name={`q${q.id}`} checked={answers[q.id] === k} onChange={() => setAnswers({ ...answers, [q.id]: k })} />
                    {c}
                  </label>
                ))}
              </li>
            ))}
          </ol>
          <button className="primary block" onClick={submit} disabled={done === 0}>
            Terminer ({done}/{test.questions.length} réponses)
          </button>
        </>
      )}
    </Shell>
  );
}
