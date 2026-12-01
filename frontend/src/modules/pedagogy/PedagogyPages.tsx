/** Lot 5 : évaluations à domicile (M17), documents (M18), avis (M20), progression (M16). */
import { FormEvent, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { ErrorNote, Field, HelpButton, Shell } from "../../components/ui";
import { api, ApiError, upload } from "../../lib/api";
import { loadSession } from "../../lib/session";
import { AiConsentToggle, ExerciseGenerator } from "../campus/CampusPages";

// --- Types -------------------------------------------------------------------

interface Assessment {
  id: number;
  subject: string;
  learner: string;
  scheduled_for: string;
  chapters: string[];
  instructions: string;
  max_score: number;
  status: string;
  score: number | null;
  score_pct: number | null;
  chapter_scores: Record<string, number>;
  comment: string;
}

interface Doc {
  id: number;
  title: string;
  kind_label: string;
  subject: string;
  chapter: string;
  tutor: string;
  size_kb: number;
  created_at: string;
  available_from: string | null;
  library: string;
  opened: boolean;
  learners: string[];
}

interface TutorAssignment {
  id: number;
  learner_id: number;
  learner: string;
  subject_id: number;
  subject: string;
  level_id: number;
  level: string;
}

interface Progress {
  first_name: string;
  series: { subject_id: number; subject: string; points: { date: string; pct: number; source: string }[] }[];
  month: { sessions: number; hours: number; cancelled: number; participation: number | null };
}

interface Reviewable {
  assignment_id: number;
  learner: string;
  subject: string;
  tutor: string;
  can_review: boolean;
  reason: string;
}

const msg = (e: unknown) => (e instanceof ApiError ? e.message : "Erreur.");
const day = (iso: string) => new Date(iso).toLocaleDateString("fr-FR", { day: "numeric", month: "short" });
const dayTime = (iso: string) =>
  new Date(iso).toLocaleString("fr-FR", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

// --- Documents : ouverture + copie hors ligne -----------------------------------

const DOC_CACHE = "teachers-docs";

async function openDoc(doc: Doc) {
  const key = `/doc-cache/${doc.id}`;
  let blob: Blob | null = null;
  try {
    const res = await fetch(`/api/v1/documents/${doc.id}/file`, {
      headers: { Authorization: `Bearer ${loadSession()?.token}` },
    });
    if (!res.ok) throw new Error();
    blob = await res.blob();
    if ("caches" in window) (await caches.open(DOC_CACHE)).put(key, new Response(blob));
  } catch {
    // Hors ligne : on relit la copie déjà téléchargée.
    const cached = "caches" in window ? await (await caches.open(DOC_CACHE)).match(key) : undefined;
    if (cached) blob = await cached.blob();
  }
  if (!blob) {
    window.alert("Document indisponible hors connexion. Ouvrez-le une fois avec du réseau.");
    return;
  }
  const url = URL.createObjectURL(new Blob([blob], { type: "application/pdf" }));
  window.open(url, "_blank") ?? window.location.assign(url);
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

function DocList({ docs, showLearners = false }: { docs: Doc[]; showLearners?: boolean }) {
  if (docs.length === 0) return <p className="muted">Aucun document pour l'instant.</p>;
  return (
    <ul className="list">
      {docs.map((d) => (
        <li key={d.id} className="card doc-row">
          <span>
            <strong>{d.title}</strong>
            {!d.opened && !showLearners && <span className="badge"> nouveau</span>}
            <span className="small muted">
              {" "}
              · {d.kind_label} · {d.subject}
              {d.chapter ? ` · ${d.chapter}` : ""}
              {showLearners ? ` · pour ${d.learners.join(", ")}` : ` · ${d.tutor}`}
              {d.available_from && new Date(d.available_from) > new Date() ? ` · visible le ${day(d.available_from)}` : ""}
              {d.library === "approved" ? " · bibliothèque" : d.library === "pending" ? " · proposé à la bibliothèque" : ""}
            </span>
          </span>
          <button className="link" onClick={() => openDoc(d)}>Ouvrir</button>
        </li>
      ))}
    </ul>
  );
}

// --- Courbe de progression (SVG, sans librairie) --------------------------------

const COLORS = ["#2563eb", "#16a34a", "#ea580c", "#9333ea", "#0891b2", "#db2777"];

export function ProgressChart({ series }: { series: Progress["series"] }) {
  const withData = series.filter((s) => s.points.length > 0);
  if (withData.length === 0) return <p className="muted">La courbe apparaîtra après le premier test ou la première évaluation.</p>;
  const dates = withData.flatMap((s) => s.points.map((p) => +new Date(p.date)));
  const [t0, t1] = [Math.min(...dates), Math.max(...dates)];
  const W = 320, H = 160, P = 28;
  const x = (d: string) => (t1 === t0 ? W / 2 : P + ((+new Date(d) - t0) / (t1 - t0)) * (W - 2 * P));
  const y = (pct: number) => H - P / 2 - (pct / 100) * (H - P);
  return (
    <div className="card chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Progression par matière">
        {[0, 50, 100].map((v) => (
          <g key={v}>
            <line x1={P} x2={W - 6} y1={y(v)} y2={y(v)} stroke="#e5e7eb" />
            <text x={2} y={y(v) + 4} fontSize="10" fill="#6b7280">{v}%</text>
          </g>
        ))}
        {withData.map((s, i) => (
          <g key={s.subject_id}>
            <polyline fill="none" stroke={COLORS[i % COLORS.length]} strokeWidth="2.5"
              points={s.points.map((p) => `${x(p.date)},${y(p.pct)}`).join(" ")} />
            {s.points.map((p, j) => (
              <circle key={j} cx={x(p.date)} cy={y(p.pct)} r="3.5" fill={COLORS[i % COLORS.length]}>
                <title>{`${s.subject} · ${day(p.date)} · ${p.pct} % (${p.source === "test" ? "test" : "évaluation"})`}</title>
              </circle>
            ))}
          </g>
        ))}
      </svg>
      <div className="legend">
        {withData.map((s, i) => (
          <span key={s.subject_id} className="small">
            <i style={{ background: COLORS[i % COLORS.length] }} /> {s.subject} ({s.points[s.points.length - 1].pct} %)
          </span>
        ))}
      </div>
    </div>
  );
}

function AssessmentList({ items }: { items: Assessment[] }) {
  if (items.length === 0) return <p className="muted">Aucune évaluation programmée.</p>;
  return (
    <ul className="list">
      {items.map((a) => (
        <li key={a.id} className="card">
          <div className="section-head">
            <strong>{a.subject}</strong>
            {a.status === "graded" ? <span className="amount small">{a.score}/{a.max_score}</span> : <span className="badge">{dayTime(a.scheduled_for)}</span>}
          </div>
          <p className="small muted">Chapitres : {a.chapters.join(", ")}</p>
          {a.instructions && a.status !== "graded" && <p className="small">{a.instructions}</p>}
          {a.comment && <p className="small">« {a.comment} »</p>}
        </li>
      ))}
    </ul>
  );
}

function MonthSummary({ m }: { m: Progress["month"] }) {
  return (
    <div className="stats">
      <div className="card"><strong>{m.sessions}</strong><span className="small muted">séances ce mois</span></div>
      <div className="card"><strong>{m.hours} h</strong><span className="small muted">de cours</span></div>
      <div className="card"><strong>{m.participation ?? "—"}/5</strong><span className="small muted">participation</span></div>
    </div>
  );
}

// --- Parent : progression d'un enfant + avis -------------------------------------

export function ParentProgressPage() {
  const { learnerId } = useParams();
  const [data, setData] = useState<Progress | null>(null);
  const [assessments, setAssessments] = useState<Assessment[]>([]);
  const [docs, setDocs] = useState<Doc[]>([]);
  const [reviewable, setReviewable] = useState<Reviewable[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Progress>(`/progress/learners/${learnerId}`).then(setData).catch((e) => setError(msg(e)));
    api<Assessment[]>("/assessments").then(setAssessments).catch(() => {});
    api<Doc[]>(`/documents/parent/${learnerId}`).then(setDocs).catch(() => {});
    api<Reviewable[]>("/reviews/parent").then(setReviewable).catch(() => {});
  }, [learnerId]);

  const mine = assessments.filter((a) => data && a.learner === data.first_name);
  return (
    <Shell title={data ? `Suivi de ${data.first_name}` : "Suivi"}>
      <Link to="/parent" className="small">← Retour</Link>
      <ErrorNote message={error} />
      {data && (
        <>
          <MonthSummary m={data.month} />
          <section><h2>Progression</h2><ProgressChart series={data.series} /></section>
          <AiConsentToggle learnerId={learnerId!} firstName={data.first_name} />
          <section><h2>Évaluations</h2><AssessmentList items={mine} /></section>
          <section><h2>Documents et épreuves</h2><DocList docs={docs} /></section>
          <section>
            <h2>Votre avis sur les tuteurs</h2>
            {reviewable.filter((r) => r.learner === data.first_name).map((r) => <ReviewForm key={r.assignment_id} item={r} />)}
          </section>
        </>
      )}
    </Shell>
  );
}

function ReviewForm({ item }: { item: Reviewable }) {
  const [rating, setRating] = useState(0);
  const [comment, setComment] = useState("");
  const [done, setDone] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const r = await api<{ status: string }>("/reviews", "POST", { assignment_id: item.assignment_id, rating, comment });
      setDone(r.status === "pending" ? "Merci ! Votre commentaire sera relu avant publication." : "Merci pour votre avis !");
    } catch (err) {
      setError(msg(err));
    }
  };

  return (
    <form className="card" onSubmit={submit}>
      <strong>{item.tutor}</strong> <span className="small muted">· {item.subject}</span>
      {done ? <p className="notice">{done}</p> : !item.can_review ? <p className="small muted">{item.reason}</p> : (
        <>
          <div className="stars" role="radiogroup" aria-label="Note">
            {[1, 2, 3, 4, 5].map((n) => (
              <button type="button" key={n} className={n <= rating ? "star on" : "star"} aria-label={`${n} sur 5`}
                onClick={() => setRating(n)}>★</button>
            ))}
          </div>
          <textarea placeholder="Un commentaire ? (facultatif)" value={comment} maxLength={1000}
            onChange={(e) => setComment(e.target.value)} />
          <ErrorNote message={error} />
          <button className="primary" disabled={rating === 0}>Envoyer</button>
        </>
      )}
    </form>
  );
}

// --- Élève : mes documents, mes évaluations, ma courbe ---------------------------

export function LearnerStudyPage() {
  const [docs, setDocs] = useState<Doc[]>([]);
  const [assessments, setAssessments] = useState<Assessment[]>([]);
  const [data, setData] = useState<Progress | null>(null);
  useEffect(() => {
    api<Doc[]>("/documents/learner").then(setDocs).catch(() => {});
    api<Assessment[]>("/assessments").then(setAssessments).catch(() => {});
    api<Progress>("/progress/me").then(setData).catch(() => {});
  }, []);
  const upcoming = assessments.filter((a) => a.status === "planned");
  return (
    <Shell title="Mes cours">
      <Link to="/eleve" className="small">← Retour</Link>
      {upcoming.length > 0 && <section><h2>Évaluations à venir</h2><AssessmentList items={upcoming} /></section>}
      <section><h2>Mes documents</h2><DocList docs={docs} /></section>
      {data && <section><h2>Ma progression</h2><ProgressChart series={data.series} /></section>}
      <section><h2>Mes notes</h2><AssessmentList items={assessments.filter((a) => a.status === "graded")} /></section>
      <HelpButton />
    </Shell>
  );
}

// --- Tuteur : évaluations, documents, avis ---------------------------------------

export function TutorPedagogyPage() {
  const [tab, setTab] = useState<"evaluations" | "documents" | "copilote" | "avis">("evaluations");
  const [assignments, setAssignments] = useState<TutorAssignment[]>([]);
  useEffect(() => {
    api<TutorAssignment[]>("/assessments/tutor/assignments").then(setAssignments).catch(() => {});
  }, []);
  return (
    <Shell title="Suivi pédagogique">
      <Link to="/tuteur" className="small">← Retour</Link>
      <div className="chips tabs">
        {(["evaluations", "documents", "copilote", "avis"] as const).map((t) => (
          <button key={t} className={tab === t ? "chip on" : "chip"} onClick={() => setTab(t)}>
            {t === "evaluations" ? "Évaluations" : t === "documents" ? "Documents" : t === "copilote" ? "Exercices IA" : "Mes avis"}
          </button>
        ))}
      </div>
      {tab === "evaluations" && <TutorAssessments assignments={assignments} />}
      {tab === "documents" && <TutorDocuments assignments={assignments} />}
      {tab === "copilote" && <ExerciseGenerator subjects={assignments} />}
      {tab === "avis" && <TutorReviews />}
    </Shell>
  );
}

function TutorAssessments({ assignments }: { assignments: TutorAssignment[] }) {
  const [items, setItems] = useState<Assessment[]>([]);
  const [form, setForm] = useState({ assignment_id: 0, when: "", chapters: "", instructions: "", max_score: 20 });
  const [grading, setGrading] = useState<Assessment | null>(null);
  const [error, setError] = useState<string | null>(null);
  const reload = () => api<Assessment[]>("/assessments").then(setItems).catch(() => {});
  useEffect(() => { reload(); }, []);

  const schedule = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await api("/assessments", "POST", {
        assignment_id: form.assignment_id, scheduled_for: new Date(form.when).toISOString(),
        chapters: form.chapters.split(","), instructions: form.instructions, max_score: form.max_score,
      });
      setForm({ ...form, when: "", chapters: "", instructions: "" });
      reload();
    } catch (err) {
      setError(msg(err));
    }
  };

  return (
    <>
      <form className="card" onSubmit={schedule}>
        <h2>Programmer une évaluation</h2>
        <Field label="Élève et matière">
          <select required value={form.assignment_id} onChange={(e) => setForm({ ...form, assignment_id: +e.target.value })}>
            <option value={0} disabled>Choisir…</option>
            {assignments.map((a) => <option key={a.id} value={a.id}>{a.learner} · {a.subject}</option>)}
          </select>
        </Field>
        <Field label="Date et heure"><input type="datetime-local" required value={form.when} onChange={(e) => setForm({ ...form, when: e.target.value })} /></Field>
        <Field label="Chapitres évalués" hint="Séparés par des virgules">
          <input required value={form.chapters} onChange={(e) => setForm({ ...form, chapters: e.target.value })} placeholder="Limites, Dérivées" />
        </Field>
        <Field label="Barème"><input type="number" min={5} max={100} value={form.max_score} onChange={(e) => setForm({ ...form, max_score: +e.target.value })} /></Field>
        <Field label="Consignes (facultatif)"><textarea value={form.instructions} onChange={(e) => setForm({ ...form, instructions: e.target.value })} /></Field>
        <ErrorNote message={error} />
        <button className="primary block" disabled={!form.assignment_id}>Programmer et prévenir la famille</button>
      </form>
      <h2>Mes évaluations</h2>
      <ul className="list">
        {items.map((a) => (
          <li key={a.id} className="card doc-row">
            <span>
              <strong>{a.learner} · {a.subject}</strong>
              <span className="small muted"> · {dayTime(a.scheduled_for)} · {a.chapters.join(", ")}</span>
            </span>
            {a.status === "graded" ? <span className="amount small">{a.score}/{a.max_score}</span>
              : <button className="secondary small-btn" onClick={() => setGrading(a)}>Noter</button>}
          </li>
        ))}
      </ul>
      {grading && <GradeSheet a={grading} onClose={() => setGrading(null)} onDone={() => { setGrading(null); reload(); }} />}
    </>
  );
}

function GradeSheet({ a, onClose, onDone }: { a: Assessment; onClose: () => void; onDone: () => void }) {
  const [score, setScore] = useState("");
  const [chapters, setChapters] = useState<Record<string, string>>({});
  const [comment, setComment] = useState("");
  const [error, setError] = useState<string | null>(null);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await api(`/assessments/${a.id}/grade`, "POST", {
        score: parseFloat(score.replace(",", ".")), comment,
        chapter_scores: Object.fromEntries(a.chapters.map((c) => [c, parseInt(chapters[c] ?? "", 10)])),
      });
      onDone();
    } catch (err) {
      setError(msg(err));
    }
  };
  return (
    <div className="overlay" role="dialog" aria-modal="true" onClick={onClose}>
      <form className="sheet" onSubmit={submit} onClick={(e) => e.stopPropagation()}>
        <h2>Noter {a.learner} · {a.subject}</h2>
        <Field label={`Note sur ${a.max_score}`}><input inputMode="decimal" required value={score} onChange={(e) => setScore(e.target.value)} /></Field>
        <p className="small muted">Réussite par chapitre (en %) — alimente le profil de niveau.</p>
        {a.chapters.map((c) => (
          <Field key={c} label={c}>
            <input type="number" min={0} max={100} required value={chapters[c] ?? ""} onChange={(e) => setChapters({ ...chapters, [c]: e.target.value })} />
          </Field>
        ))}
        <Field label="Appréciation pour les parents"><textarea value={comment} onChange={(e) => setComment(e.target.value)} /></Field>
        <ErrorNote message={error} />
        <button className="primary block">Enregistrer la note</button>
      </form>
    </div>
  );
}

function TutorDocuments({ assignments }: { assignments: TutorAssignment[] }) {
  const [docs, setDocs] = useState<Doc[]>([]);
  const [subjectKey, setSubjectKey] = useState("");
  const [learners, setLearners] = useState<number[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const reload = () => api<Doc[]>("/documents/tutor").then(setDocs).catch(() => {});
  useEffect(() => { reload(); }, []);

  // Une « cible » = une matière dans une classe ; on propose les élèves correspondants.
  const targets = Array.from(new Map(assignments.map((a) => [`${a.subject_id}-${a.level_id}`, a])).values());
  const target = targets.find((a) => `${a.subject_id}-${a.level_id}` === subjectKey);
  const candidates = assignments.filter((a) => target && a.subject_id === target.subject_id && a.level_id === target.level_id);

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!target) return;
    const form = new FormData(e.currentTarget);
    form.set("subject_id", String(target.subject_id));
    form.set("level_id", String(target.level_id));
    form.set("learner_ids", learners.join(","));
    const when = form.get("available_from_local") as string;
    form.delete("available_from_local");
    if (when) form.set("available_from", new Date(when).toISOString());
    setBusy(true);
    setError(null);
    try {
      await upload("/documents/tutor", form);
      e.currentTarget.reset();
      setLearners([]);
      reload();
    } catch (err) {
      setError(msg(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <form className="card" onSubmit={submit}>
        <h2>Déposer un PDF</h2>
        <Field label="Titre"><input name="title" required maxLength={150} placeholder="Épreuve de maths — Bac blanc" /></Field>
        <Field label="Type">
          <select name="kind" defaultValue="exam">
            <option value="exam">Épreuve / sujet</option>
            <option value="correction">Corrigé</option>
            <option value="exercises">Exercices</option>
            <option value="sheet">Fiche de cours</option>
          </select>
        </Field>
        <Field label="Matière et classe">
          <select required value={subjectKey} onChange={(e) => { setSubjectKey(e.target.value); setLearners([]); }}>
            <option value="" disabled>Choisir…</option>
            {targets.map((a) => <option key={`${a.subject_id}-${a.level_id}`} value={`${a.subject_id}-${a.level_id}`}>{a.subject} · {a.level}</option>)}
          </select>
        </Field>
        {candidates.length > 0 && (
          <div className="chips">
            {candidates.map((a) => (
              <button type="button" key={a.learner_id} className={learners.includes(a.learner_id) ? "chip on" : "chip"}
                onClick={() => setLearners(learners.includes(a.learner_id) ? learners.filter((x) => x !== a.learner_id) : [...learners, a.learner_id])}>
                {a.learner}
              </button>
            ))}
          </div>
        )}
        <Field label="Chapitre (facultatif)"><input name="chapter" maxLength={120} /></Field>
        <Field label="Visible à partir du (facultatif)" hint="Pour publier un corrigé après l'évaluation">
          <input name="available_from_local" type="datetime-local" />
        </Field>
        <Field label="Fichier PDF"><input name="file" type="file" accept="application/pdf" required /></Field>
        <label className="check small"><input type="checkbox" name="propose_library" value="true" /> Proposer à la bibliothèque Teachers</label>
        <ErrorNote message={error} />
        <button className="primary block" disabled={busy || learners.length === 0}>{busy ? "Envoi…" : "Envoyer aux élèves"}</button>
      </form>
      <h2>Mes documents</h2>
      <DocList docs={docs} showLearners />
    </>
  );
}

function TutorReviews() {
  const [data, setData] = useState<{ average: number | null; count: number; reviews: { rating: number; comment: string; created_at: string }[] } | null>(null);
  useEffect(() => { api<typeof data>("/reviews/tutor").then(setData).catch(() => {}); }, []);
  if (!data) return null;
  return (
    <>
      <div className="card id-card">
        <span className="muted small">Note des familles</span>
        <strong>{data.average !== null ? `${data.average}/5` : "—"}</strong>
        <span className="small muted">{data.count} avis publié(s)</span>
      </div>
      <ul className="list">
        {data.reviews.map((r, i) => (
          <li key={i} className="card">
            <span className="stars-static">{"★".repeat(r.rating)}{"☆".repeat(5 - r.rating)}</span>
            {r.comment && <p className="small">{r.comment}</p>}
            <span className="small muted">{day(r.created_at)}</span>
          </li>
        ))}
      </ul>
    </>
  );
}
