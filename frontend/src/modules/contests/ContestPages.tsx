/** Lot 6 : concours (M30), tests blancs (M31), plan de préparation (M42), assistant Direction (M44). */
import { FormEvent, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { ErrorNote, Field, Shell } from "../../components/ui";
import { api, ApiError, formatXaf } from "../../lib/api";
import { loadSession } from "../../lib/session";

interface Contest {
  id: number;
  name: string;
  organizer: string;
  track_label: string;
  city: string;
  description: string;
  subjects: string[];
  registration_opens: string | null;
  registration_closes: string | null;
  exam_date: string | null;
  results_date: string | null;
  days_to_exam: number | null;
  fees_xaf: number | null;
  seats: number | null;
  source_url: string;
  followed: boolean;
}

interface Week { week: number; start: string; focus: string[]; tasks: string[] }
interface Plan {
  id: number;
  learner: string | null;
  hours_per_week: number;
  source: string;
  advice: string;
  weeks: Week[];
  current_week: number | null;
}
interface ContestDetail extends Contest {
  mocks: { id: number; title: string; subject: string; question_count: number; duration_minutes: number; best_score: number | null }[];
  plans: Plan[];
}

const msg = (e: unknown) => (e instanceof ApiError ? e.message : "Erreur.");
const fmt = (d: string | null) => (d ? new Date(d).toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" }) : "à confirmer");
const home = () => {
  const role = loadSession()?.role;
  return role === "parent" ? "/parent" : role === "learner" ? "/eleve" : role === "tutor" ? "/tuteur" : "/etudiant";
};

export function ContestsPage() {
  const [items, setItems] = useState<Contest[] | null>(null);
  useEffect(() => { api<Contest[]>("/contests").then(setItems).catch(() => setItems([])); }, []);
  return (
    <Shell title="Concours">
      <Link to={home()} className="small">← Retour</Link>
      <p className="muted small">Suivez un concours pour recevoir les rappels (inscriptions, épreuve) et un plan de préparation.</p>
      {items?.length === 0 && <div className="card placeholder">Aucun concours publié pour l'instant.</div>}
      <ul className="list">
        {items?.map((c) => (
          <li key={c.id}>
            <Link to={`/concours/${c.id}`} className="card contest">
              <div className="section-head">
                <strong>{c.name}</strong>
                {c.days_to_exam !== null && <span className="badge">J-{c.days_to_exam}</span>}
              </div>
              <span className="small muted">{c.organizer} · {c.track_label}{c.followed ? " · suivi ✓" : ""}</span>
              <span className="small">Inscriptions jusqu'au {fmt(c.registration_closes)} · épreuve le {fmt(c.exam_date)}</span>
            </Link>
          </li>
        ))}
      </ul>
    </Shell>
  );
}

export function ContestDetailPage() {
  const { contestId } = useParams();
  const role = loadSession()?.role;
  const [c, setC] = useState<ContestDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const reload = () => api<ContestDetail>(`/contests/${contestId}`).then(setC).catch((e) => setError(msg(e)));
  useEffect(() => { reload(); }, [contestId]);

  const toggle = async () => {
    if (!c) return;
    await api(`/contests/${c.id}/${c.followed ? "unfollow" : "follow"}`, "POST", {});
    reload();
  };

  return (
    <Shell title={c?.name ?? "Concours"}>
      <Link to="/concours" className="small">← Tous les concours</Link>
      <ErrorNote message={error} />
      {c && (
        <>
          <div className="card">
            <p className="small muted">{c.organizer} · {c.track_label}{c.city ? ` · ${c.city}` : ""}</p>
            <ul className="lines">
              <li><span>Ouverture des inscriptions</span><span>{fmt(c.registration_opens)}</span></li>
              <li><span>Clôture des inscriptions</span><span>{fmt(c.registration_closes)}</span></li>
              <li><span>Épreuve</span><span>{fmt(c.exam_date)}</span></li>
              <li><span>Résultats</span><span>{fmt(c.results_date)}</span></li>
              {c.fees_xaf !== null && <li><span>Frais</span><span>{formatXaf(c.fees_xaf)}</span></li>}
              {c.seats !== null && <li><span>Places</span><span>{c.seats}</span></li>}
            </ul>
            {c.subjects.length > 0 && <p className="small">Matières : {c.subjects.join(", ")}</p>}
            {c.description && <p className="small">{c.description}</p>}
            {c.source_url && <a className="small" href={c.source_url} target="_blank" rel="noreferrer">Source officielle ↗</a>}
            <button className={c.followed ? "secondary block" : "primary block"} onClick={toggle}>
              {c.followed ? "Ne plus suivre" : "Suivre ce concours"}
            </button>
          </div>

          {role !== "tutor" && <PlanSection contest={c} onCreated={reload} />}

          {c.mocks.length > 0 && (
            <section>
              <h2>Tests blancs</h2>
              <ul className="list">
                {c.mocks.map((m) => (
                  <li key={m.id} className="card doc-row">
                    <span>
                      <strong>{m.title}</strong>
                      <span className="small muted"> · {m.question_count} questions · {m.duration_minutes} min
                        {m.best_score !== null ? ` · meilleur score ${m.best_score} %` : ""}</span>
                    </span>
                    {(role === "learner" || role === "student")
                      ? <Link className="secondary small-btn" to={`/test-blanc/${m.id}`}>Commencer</Link>
                      : <span className="small muted">depuis l'espace élève</span>}
                  </li>
                ))}
              </ul>
            </section>
          )}
        </>
      )}
    </Shell>
  );
}

function PlanSection({ contest, onCreated }: { contest: ContestDetail; onCreated: () => void }) {
  const role = loadSession()?.role;
  const [children, setChildren] = useState<{ id: number; first_name: string }[]>([]);
  const [learnerId, setLearnerId] = useState<number | null>(null);
  const [hours, setHours] = useState(6);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (role === "parent") api<{ id: number; first_name: string }[]>("/parent/learners").then((l) => {
      setChildren(l);
      setLearnerId(l[0]?.id ?? null);
    }).catch(() => {});
  }, [role]);
  const plan = contest.plans[0];

  const make = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api(`/contests/${contest.id}/plan`, "POST", { hours_per_week: hours, learner_id: learnerId });
      onCreated();
    } catch (err) {
      setError(msg(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section>
      <h2>Plan de préparation</h2>
      {plan && <PlanView plan={plan} />}
      <form className="card" onSubmit={make}>
        {role === "parent" && (
          <Field label="Pour quel enfant ?">
            <select value={learnerId ?? ""} onChange={(e) => setLearnerId(+e.target.value)}>
              {children.map((c) => <option key={c.id} value={c.id}>{c.first_name}</option>)}
            </select>
          </Field>
        )}
        <Field label="Heures de travail par semaine"><input type="number" min={2} max={40} value={hours} onChange={(e) => setHours(+e.target.value)} /></Field>
        <ErrorNote message={error} />
        <button className="primary block" disabled={busy}>{busy ? "Préparation du plan…" : plan ? "Refaire le plan" : "Créer mon plan"}</button>
        <p className="small muted">Le plan tient compte du niveau mesuré par matière. Rappel des objectifs chaque lundi.</p>
      </form>
    </section>
  );
}

function PlanView({ plan }: { plan: Plan }) {
  const [open, setOpen] = useState<number | null>(plan.current_week ?? 1);
  return (
    <div className="card plan">
      <p className="small">{plan.advice}</p>
      <p className="small muted">{plan.learner ? `Pour ${plan.learner} · ` : ""}{plan.hours_per_week} h/semaine · {plan.source === "ai" ? "proposé par l'IA" : "plan standard"}</p>
      <ol className="weeks">
        {plan.weeks.map((w) => (
          <li key={w.week} className={w.week === plan.current_week ? "current" : ""}>
            <button className="link" onClick={() => setOpen(open === w.week ? null : w.week)}>
              Semaine {w.week} · {new Date(w.start).toLocaleDateString("fr-FR", { day: "numeric", month: "short" })} — {w.focus.join(", ")}
            </button>
            {open === w.week && <ul className="small">{w.tasks.map((t, i) => <li key={i}>{t}</li>)}</ul>}
          </li>
        ))}
      </ol>
    </div>
  );
}

// --- Test blanc chronométré ----------------------------------------------------------

interface Attempt {
  id: number;
  mock: string;
  status: string;
  seconds_left: number;
  questions: { id: number; chapter: string; statement: string; choices: string[] }[];
  answers: Record<string, number>;
  score_pct: number | null;
  chapter_scores: Record<string, number>;
  corrections: { id: number; correct_index: number; explanation: string }[];
}

export function MockExamPage() {
  const { mockId } = useParams();
  const navigate = useNavigate();
  const [a, setA] = useState<Attempt | null>(null);
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [left, setLeft] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const sent = useRef(false);

  useEffect(() => {
    api<Attempt>(`/contests/mocks/${mockId}/start`, "POST", {}).then((x) => {
      setA(x);
      setAnswers(x.answers);
      setLeft(x.seconds_left);
    }).catch((e) => setError(msg(e)));
  }, [mockId]);

  const submit = async () => {
    if (!a || sent.current) return;
    sent.current = true;
    try {
      setA(await api<Attempt>(`/contests/attempts/${a.id}/submit`, "POST", { answers }));
    } catch (e) {
      setError(msg(e));
    }
  };

  useEffect(() => {
    if (!a || a.status !== "started") return;
    const t = setInterval(() => setLeft((s) => {
      if (s <= 1) { clearInterval(t); submit(); return 0; }
      return s - 1;
    }), 1000);
    return () => clearInterval(t);
  }, [a?.id, a?.status]);

  const choose = (qid: number, i: number) => {
    const next = { ...answers, [String(qid)]: i };
    setAnswers(next);
    if (a) api(`/contests/attempts/${a.id}/answers`, "PUT", { answers: { [String(qid)]: i } }).catch(() => {});
  };

  if (error) return <Shell title="Test blanc"><ErrorNote message={error} /><button className="link" onClick={() => navigate(-1)}>← Retour</button></Shell>;
  if (!a) return <Shell title="Test blanc"><p className="muted">Préparation du sujet…</p></Shell>;
  const done = a.status !== "started";
  const corr = Object.fromEntries(a.corrections.map((c) => [c.id, c]));
  return (
    <Shell title={a.mock}>
      {!done ? (
        <div className={`timer ${left < 60 ? "urgent" : ""}`}>{Math.floor(left / 60)}:{String(left % 60).padStart(2, "0")}</div>
      ) : (
        <div className="card id-card">
          <span className="muted small">{a.status === "expired" ? "Temps écoulé" : "Résultat"}</span>
          <strong>{a.score_pct} %</strong>
          <span className="small">{Object.entries(a.chapter_scores).map(([ch, v]) => `${ch} ${v} %`).join(" · ")}</span>
        </div>
      )}
      <ol className="quiz">
        {a.questions.map((q) => (
          <li key={q.id} className="card">
            <span className="small muted">{q.chapter}</span>
            <p>{q.statement}</p>
            {q.choices.map((ch, i) => {
              const picked = answers[String(q.id)] === i;
              const right = done && corr[q.id]?.correct_index === i;
              return (
                <button key={i} disabled={done} onClick={() => choose(q.id, i)}
                  className={`choice ${picked ? "picked" : ""} ${right ? "right" : done && picked ? "wrong" : ""}`}>{ch}</button>
              );
            })}
            {done && corr[q.id]?.explanation && <p className="small muted">{corr[q.id].explanation}</p>}
          </li>
        ))}
      </ol>
      {!done ? <button className="primary block" onClick={submit}>Rendre ma copie</button>
        : <button className="secondary block" onClick={() => navigate(-1)}>Terminer</button>}
    </Shell>
  );
}

// --- Assistant Direction (tuteur) -----------------------------------------------------

interface AssistantMsg { id: number; role: string; body: string; escalated: boolean; sources: string[] }

export function DirectionAssistantPage() {
  const [msgs, setMsgs] = useState<AssistantMsg[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { api<AssistantMsg[]>("/assistant/direction").then(setMsgs).catch(() => {}); }, []);
  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth" }); }, [msgs.length]);

  const send = async (question: string, viaVoice = false) => {
    if (!question.trim()) return;
    setBusy(true);
    setError(null);
    setMsgs((m) => [...m, { id: -Date.now(), role: "user", body: question, escalated: false, sources: [] }]);
    setText("");
    try {
      const answer = await api<AssistantMsg>("/assistant/direction", "POST", { question, via_voice: viaVoice });
      setMsgs((m) => [...m, answer]);
      return answer;
    } catch (e) {
      setError(msg(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Shell title="Assistant Direction">
      <Link to="/tuteur" className="small">← Retour</Link>
      <p className="small muted">Posez vos questions sur le fonctionnement de Teachers. Si l'assistant ne sait pas, il transmet à la direction.</p>
      <div className="chat">
        {msgs.map((m) => (
          <div key={m.id} className={`bubble ${m.role === "user" ? "mine" : "admin"} ${m.escalated ? "escalated" : ""}`}>
            {m.body}
            {m.sources.length > 0 && <span className="small muted block">Guide : {m.sources[0]}</span>}
          </div>
        ))}
        <div ref={end} />
      </div>
      <ErrorNote message={error} />
      <form className="composer with-mic" onSubmit={(e) => { e.preventDefault(); send(text); }}>
        <VoiceButton onText={(t) => send(t, true)} disabled={busy} />
        <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Votre question…" maxLength={1500} />
        <button className="primary" disabled={busy || !text.trim()}>Envoyer</button>
      </form>
    </Shell>
  );
}

/** Dictée vocale du navigateur (aucun coût, rien ne transite par Teachers). Masqué si non supporté. */
export function VoiceButton({ onText, disabled }: { onText: (t: string) => void; disabled?: boolean }) {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
  const [listening, setListening] = useState(false);
  if (!SR) return null;
  const start = () => {
    const rec = new SR();
    rec.lang = "fr-FR";
    rec.interimResults = false;
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    rec.onresult = (e: any) => onText(e.results[0][0].transcript);
    rec.onend = () => setListening(false);
    setListening(true);
    rec.start();
  };
  return (
    <button type="button" className={`mic ${listening ? "on" : ""}`} onClick={start} disabled={disabled || listening}
      aria-label="Parler">🎤</button>
  );
}

/** Lecture à voix haute d'une réponse (synthèse vocale du téléphone). */
export function speak(text: string) {
  if (!("speechSynthesis" in window)) return;
  const u = new SpeechSynthesisUtterance(text);
  u.lang = "fr-FR";
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(u);
}
