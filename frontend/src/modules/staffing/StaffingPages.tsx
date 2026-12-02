import { FormEvent, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { ErrorNote, Field, Shell } from "../../components/ui";
import { api, ApiError } from "../../lib/api";

interface Absence {
  id: number;
  start_date: string;
  end_date: string;
  kind: string;
  kind_label: string;
  reason: string;
  status: "requested" | "approved" | "rejected" | "cancelled";
  status_label: string;
  decision_note: string;
  sessions: number;
}

const KINDS = [
  ["illness", "Maladie"],
  ["family", "Raison familiale"],
  ["exam", "Examen / concours"],
  ["travel", "Voyage"],
  ["other", "Autre"],
];
const fmt = (d: string) => new Date(d + "T12:00:00").toLocaleDateString("fr-FR", { weekday: "short", day: "numeric", month: "short" });
const today = () => new Date().toISOString().slice(0, 10);

/** Tuteur : demander une absence, suivre la décision, annuler sa demande. */
export function TutorAbsencesPage() {
  const [items, setItems] = useState<Absence[]>([]);
  const [start, setStart] = useState(today());
  const [end, setEnd] = useState(today());
  const [kind, setKind] = useState("illness");
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const load = () => api<Absence[]>("/staffing/tutor/absences").then(setItems).catch(() => {});
  useEffect(() => void load(), []);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const a = await api<Absence>("/staffing/tutor/absences", "POST", { start_date: start, end_date: end, kind, reason });
      setNotice(`Demande envoyée : ${a.sessions} séance(s) concernée(s). La direction trouve un remplaçant et prévient les familles.`);
      setReason("");
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Envoi impossible.");
    }
  };
  const cancel = async (a: Absence) => {
    await api(`/staffing/tutor/absences/${a.id}/cancel`, "POST").catch((e) => setError(e.message));
    load();
  };

  return (
    <Shell title="Mes absences">
      <Link to="/tuteur" className="small">← Accueil</Link>
      <form className="card form" onSubmit={submit}>
        <h2>Demander une absence</h2>
        <p className="small muted">Prévenez au plus tôt : vos élèves gardent leurs cours avec un remplaçant validé, payé au prorata des séances assurées.</p>
        <div className="row">
          <Field label="Du"><input type="date" value={start} min={today()} onChange={(e) => { setStart(e.target.value); if (e.target.value > end) setEnd(e.target.value); }} required /></Field>
          <Field label="Au"><input type="date" value={end} min={start} onChange={(e) => setEnd(e.target.value)} required /></Field>
        </div>
        <Field label="Motif">
          <select value={kind} onChange={(e) => setKind(e.target.value)}>
            {KINDS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </Field>
        <Field label="Précision (facultatif)"><input value={reason} maxLength={200} onChange={(e) => setReason(e.target.value)} /></Field>
        <ErrorNote message={error} />
        <button className="primary">Envoyer la demande</button>
      </form>
      {notice && <p className="notice">{notice}</p>}
      <h2>Historique</h2>
      {!items.length && <p className="muted">Aucune demande.</p>}
      <ul className="list">
        {items.map((a) => (
          <li key={a.id} className="card">
            <strong>{fmt(a.start_date)}{a.end_date !== a.start_date && ` → ${fmt(a.end_date)}`}</strong>
            <span className="small muted">{a.kind_label}{a.reason && ` · ${a.reason}`} · {a.sessions} séance(s)</span>
            <span className={`badge status-${a.status}`}>{a.status_label}</span>
            {a.decision_note && <p className="small">Direction : {a.decision_note}</p>}
            {a.status === "requested" && <button className="link danger" onClick={() => cancel(a)}>Retirer la demande</button>}
          </li>
        ))}
      </ul>
    </Shell>
  );
}

/** Parent : signaler l'absence d'un enfant ; les séances de la période sont annulées et le tuteur prévenu. */
export function LearnerAbsencePage() {
  const { learnerId } = useParams();
  const [start, setStart] = useState(today());
  const [end, setEnd] = useState(today());
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const r = await api<{ learner: string; cancelled_sessions: number }>(`/staffing/parent/learners/${learnerId}/absences`, "POST",
        { start_date: start, end_date: end, reason });
      setDone(`${r.learner} : ${r.cancelled_sessions} séance(s) annulée(s). Le tuteur est prévenu.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Envoi impossible.");
    }
  };

  return (
    <Shell title="Signaler une absence">
      <Link to="/parent" className="small">← Mes enfants</Link>
      {done ? <p className="notice">{done}</p> : (
        <form className="card form" onSubmit={submit}>
          <p className="small muted">Voyage, maladie, examen… Les cours de la période sont annulés et le tuteur est prévenu.</p>
          <div className="row">
            <Field label="Du"><input type="date" value={start} min={today()} onChange={(e) => { setStart(e.target.value); if (e.target.value > end) setEnd(e.target.value); }} required /></Field>
            <Field label="Au"><input type="date" value={end} min={start} onChange={(e) => setEnd(e.target.value)} required /></Field>
          </div>
          <Field label="Motif"><input value={reason} required minLength={5} maxLength={200} onChange={(e) => setReason(e.target.value)} /></Field>
          <ErrorNote message={error} />
          <button className="primary">Signaler l'absence</button>
        </form>
      )}
    </Shell>
  );
}
