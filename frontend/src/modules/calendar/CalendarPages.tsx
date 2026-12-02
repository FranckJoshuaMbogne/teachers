import { FormEvent, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { ErrorNote, Field, Shell } from "../../components/ui";
import { api, ApiError } from "../../lib/api";
import { loadSession } from "../../lib/session";
import { SessionActionDialog } from "./SessionActions";

export interface SessionItem {
  id: number;
  start: string;
  end: string;
  status: "planned" | "started" | "completed" | "confirmed" | "disputed" | "cancelled";
  status_label: string;
  mode: "home" | "online";
  meeting_url: string;
  actual_start: string | null;
  actual_end: string | null;
  duration_minutes: number | null;
  can_start: boolean;
  can_finish: boolean;
  can_confirm: boolean;
  can_go_online: boolean;
  subject: string;
  learner: string;
  tutor: string;
  cancel_reason: string;
  rescheduled: boolean;
  paused: boolean;
  can_cancel: boolean;
  can_reschedule: boolean;
  substitute: string | null;
  is_substitute: boolean;
}

const dayLabel = (iso: string) =>
  new Date(iso).toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" });
const hour = (iso: string) => new Date(iso).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });

export function NextSessionCard({ who }: { who: "parent" | "learner" | "tutor" }) {
  const [s, setS] = useState<SessionItem | null | undefined>(undefined);
  useEffect(() => void api<SessionItem | null>("/scheduling/next").then(setS).catch(() => setS(null)), []);
  if (s === undefined) return null;
  if (s === null) return <div className="card placeholder">Aucun cours programmé pour l'instant.</div>;
  return (
    <div className="card next">
      <span className="small muted">Prochain cours</span>
      <strong>{s.subject}{who !== "learner" ? ` · ${s.learner}` : ""}</strong>
      <span className="when">{dayLabel(s.start)} · {hour(s.start)}–{hour(s.end)}</span>
      {who !== "tutor" && <span className="small muted">avec {s.tutor}{s.substitute ? " (remplaçant)" : ""}</span>}
      {who === "tutor" && s.is_substitute && <span className="small muted">Remplacement</span>}
      {s.paused && <span className="small error">Séances en pause : contactez le service Teachers.</span>}
    </div>
  );
}

/** Liste des séances des prochains jours, groupées par jour, avec annulation et report. */
export function SessionList({ days = 14, compact = false }: { days?: number; compact?: boolean }) {
  const role = loadSession()?.role;
  const [items, setItems] = useState<SessionItem[]>([]);
  const [acting, setActing] = useState<{ s: SessionItem; mode: "cancel" | "move" } | null>(null);
  const [tracking, setTracking] = useState<{ s: SessionItem; mode: "start" | "finish" | "online" } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const detailBase = role === "parent" ? "/parent/seance" : role === "tutor" ? "/tuteur/seance" : "/eleve/seance";
  const parentStart = async (s: SessionItem) => {
    await api(`/tracking/sessions/${s.id}/parent-start`, "POST").catch((e) => setNotice(e.message));
    load();
  };

  const load = () => api<SessionItem[]>(`/scheduling/calendar?days=${days}`).then(setItems).catch(() => {});
  useEffect(() => void load(), [days]);

  const groups = items.reduce<Record<string, SessionItem[]>>((acc, s) => {
    (acc[dayLabel(s.start)] ??= []).push(s);
    return acc;
  }, {});

  if (!items.length) return <p className="muted">Aucune séance sur les {days} prochains jours.</p>;
  return (
    <>
      {Object.entries(groups).map(([day, list]) => (
        <div key={day} className="day">
          <h3 className="day-title">{day}</h3>
          <ul className="list">
            {list.map((s) => (
              <li key={s.id} className={`card session ${s.status}`}>
                <div className="session-main">
                  <span className="time">{hour(s.start)}</span>
                  <div>
                    <strong>{s.subject}{s.substitute && (role !== "tutor" || s.is_substitute) && <span className="badge sub">Remplaçant</span>}</strong>
                    <span className="small muted">
                      {role === "tutor" ? s.learner : role === "parent" ? `${s.learner} · ${s.tutor}` : s.tutor}
                      {s.rescheduled && " · déplacée"}
                      {s.substitute && role === "tutor" && !s.is_substitute && ` · remplacé par ${s.substitute}`}
                      {s.mode === "online" && " · en ligne"}
                    </span>
                    {s.status === "cancelled" && <span className="small error">Annulée : {s.cancel_reason}</span>}
                    {s.status !== "planned" && s.status !== "cancelled" && (
                      <span className={`small state ${s.status}`}>
                        {s.status_label}
                        {s.actual_start && ` · ${hour(s.actual_start)}`}
                        {s.actual_end && `–${hour(s.actual_end)}`}
                        {s.duration_minutes !== null && ` (${s.duration_minutes} min)`}
                      </span>
                    )}
                    {s.meeting_url && s.status !== "cancelled" && <a className="small" href={s.meeting_url} target="_blank" rel="noopener">Rejoindre sur Google Meet</a>}
                  </div>
                </div>
                {!compact && (
                  <div className="session-actions">
                    {s.can_start && role === "tutor" && <button className="primary small-btn" onClick={() => setTracking({ s, mode: "start" })}>Démarrer</button>}
                    {s.can_start && role === "parent" && <button className="link" onClick={() => parentStart(s)}>Valider le début</button>}
                    {s.can_finish && <button className="primary small-btn" onClick={() => setTracking({ s, mode: "finish" })}>Terminer</button>}
                    {s.can_confirm && <Link className="primary small-btn" to={`${detailBase}/${s.id}`}>Compte rendu</Link>}
                    {["completed", "confirmed", "disputed"].includes(s.status) && !s.can_confirm && <Link className="link" to={`${detailBase}/${s.id}`}>Compte rendu</Link>}
                    {s.can_go_online && <button className="link" onClick={() => setTracking({ s, mode: "online" })}>En ligne</button>}
                    {s.can_reschedule && <button className="link" onClick={() => setActing({ s, mode: "move" })}>Déplacer</button>}
                    {s.can_cancel && <button className="link danger" onClick={() => setActing({ s, mode: "cancel" })}>Annuler</button>}
                  </div>
                )}
                {compact && ["completed", "confirmed", "disputed"].includes(s.status) && (
                  <Link className="link" to={`${detailBase}/${s.id}`}>Compte rendu</Link>
                )}
              </li>
            ))}
          </ul>
        </div>
      ))}
      {notice && <p className="notice">{notice}</p>}
      {acting && <SessionDialog {...acting} onClose={() => setActing(null)} onDone={() => { setActing(null); load(); }} />}
      {tracking && (
        <SessionActionDialog sessionId={tracking.s.id} label={`${tracking.s.subject} · ${tracking.s.learner} · ${hour(tracking.s.start)}`}
          mode={tracking.mode} online={tracking.s.mode === "online"} onClose={() => setTracking(null)} onDone={(m) => { setTracking(null); setNotice(m ?? null); load(); }} />
      )}
    </>
  );
}

function SessionDialog({ s, mode, onClose, onDone }: { s: SessionItem; mode: "cancel" | "move"; onClose: () => void; onDone: () => void }) {
  const [reason, setReason] = useState("");
  const [start, setStart] = useState(s.start.slice(0, 16));
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      if (mode === "cancel") await api(`/scheduling/sessions/${s.id}/cancel`, "POST", { reason });
      else await api(`/scheduling/sessions/${s.id}/reschedule`, "POST", { start });
      onDone();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erreur.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="overlay" role="dialog" aria-modal="true" onClick={onClose}>
      <form className="sheet" onSubmit={submit} onClick={(e) => e.stopPropagation()}>
        <h2>{mode === "cancel" ? "Annuler la séance" : "Déplacer la séance"}</h2>
        <p className="muted">{s.subject} · {dayLabel(s.start)} à {hour(s.start)}</p>
        {mode === "cancel" ? (
          <Field label="Motif" hint="Transmis à l'autre partie et à l'administration.">
            <textarea rows={3} value={reason} onChange={(e) => setReason(e.target.value)} required minLength={5} />
          </Field>
        ) : (
          <Field label="Nouvel horaire" hint="La famille est prévenue automatiquement.">
            <input type="datetime-local" value={start} onChange={(e) => setStart(e.target.value)} required />
          </Field>
        )}
        <ErrorNote message={error} />
        <button className="primary" disabled={busy}>{mode === "cancel" ? "Confirmer l'annulation" : "Déplacer"}</button>
        <button type="button" className="secondary" onClick={onClose}>Retour</button>
      </form>
    </div>
  );
}

export function ParentCalendarPage() {
  return (
    <Shell title="Calendrier des cours">
      <Link to="/parent" className="small">← Retour</Link>
      <SessionList days={28} />
    </Shell>
  );
}

const WEEKDAYS = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"];
type Range = { weekday: number; start_time: string; end_time: string };

export function AvailabilityPage() {
  const [ranges, setRanges] = useState<Range[]>([]);
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => void api<Range[]>("/scheduling/availability").then((r) => setRanges(r.map((x) => ({ ...x, start_time: x.start_time.slice(0, 5), end_time: x.end_time.slice(0, 5) })))), []);

  const add = (weekday: number) => setRanges([...ranges, { weekday, start_time: "16:00", end_time: "19:00" }]);
  const update = (i: number, patch: Partial<Range>) => setRanges(ranges.map((r, j) => (j === i ? { ...r, ...patch } : r)));
  const remove = (i: number) => setRanges(ranges.filter((_, j) => j !== i));

  const save = async () => {
    setError(null);
    setStatus(null);
    try {
      await api("/scheduling/availability", "PUT", ranges);
      setStatus("Disponibilités enregistrées.");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Erreur.");
    }
  };

  return (
    <Shell title="Mes disponibilités">
      <Link to="/tuteur" className="small">← Retour</Link>
      <p className="muted">Les créneaux de cours sont placés uniquement dans ces plages.</p>
      {WEEKDAYS.map((label, wd) => (
        <div key={wd} className="card avail-day">
          <div className="section-head">
            <strong>{label}</strong>
            <button className="link" onClick={() => add(wd)}>+ Ajouter</button>
          </div>
          {ranges.map((r, i) =>
            r.weekday === wd ? (
              <div key={i} className="avail-row">
                <input type="time" value={r.start_time} onChange={(e) => update(i, { start_time: e.target.value })} />
                <span>à</span>
                <input type="time" value={r.end_time} onChange={(e) => update(i, { end_time: e.target.value })} />
                <button className="link danger" onClick={() => remove(i)} aria-label="Supprimer">✕</button>
              </div>
            ) : null,
          )}
        </div>
      ))}
      <ErrorNote message={error} />
      {status && <p className="small">{status}</p>}
      <button className="primary block" onClick={save}>Enregistrer</button>
    </Shell>
  );
}
