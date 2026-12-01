import { VoiceButton } from "../contests/ContestPages";
import { FormEvent, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { ErrorNote, Field, Shell } from "../../components/ui";
import { api, ApiError } from "../../lib/api";
import { sendOrQueue } from "../../lib/offline";
import { loadSession } from "../../lib/session";

const hour = (iso: string | null) => (iso ? new Date(iso).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" }) : "—");
const day = (iso: string) => new Date(iso).toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" });
const dur = (m: number | null) => (m === null ? "—" : `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")}`);

type Mode = "start" | "finish" | "online" | "dispute" | "incident";

function useSubmit(onDone: (msg?: string) => void) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const run = async (fn: () => Promise<string | void>) => {
    setError(null);
    setBusy(true);
    try {
      onDone((await fn()) || undefined);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Erreur.");
    } finally {
      setBusy(false);
    }
  };
  return { error, busy, run };
}

/** Fenêtres d'action sur une séance : démarrer (code), terminer (compte rendu), cours en ligne, contester, incident. */
export function SessionActionDialog({ sessionId, label, mode, online = false, onClose, onDone }: {
  sessionId: number; label: string; mode: Mode; online?: boolean; onClose: () => void; onDone: (msg?: string) => void;
}) {
  const { error, busy, run } = useSubmit(onDone);
  const [code, setCode] = useState("");
  const [text, setText] = useState("");
  const [report, setReport] = useState({ chapters: "", exercises: "", participation: 0, homework: "", recommendation: "" });
  const [notes, setNotes] = useState("");
  const [drafting, setDrafting] = useState(false);
  const [draftNote, setDraftNote] = useState<string | null>(null);

  // M43 : brouillon du compte rendu à partir de notes rapides (ou dictées), relu par le tuteur avant envoi.
  const draft = async () => {
    setDrafting(true);
    setDraftNote(null);
    try {
      const d = await api<typeof report & { source: string }>(`/tutoring-ai/copilot/sessions/${sessionId}/draft-report`, "POST", { notes });
      setReport({ chapters: d.chapters, exercises: d.exercises, participation: d.participation, homework: d.homework, recommendation: d.recommendation });
      setDraftNote("Brouillon rempli : relisez et corrigez avant d'envoyer.");
    } catch (e) {
      setDraftNote(e instanceof Error ? e.message : "Brouillon indisponible.");
    } finally {
      setDrafting(false);
    }
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    run(async () => {
      if (mode === "start") {
        const r = await sendOrQueue(`/tracking/sessions/${sessionId}/start`, { code }, `Démarrage ${label}`);
        return r === "queued" ? "Pas de réseau : le démarrage est enregistré sur le téléphone et sera envoyé dès le retour du réseau." : undefined;
      }
      if (mode === "finish") {
        const r = await sendOrQueue(`/tracking/sessions/${sessionId}/finish`, report, `Fin ${label}`);
        return r === "queued" ? "Pas de réseau : la fin et le compte rendu seront envoyés dès le retour du réseau." : undefined;
      }
      if (mode === "online") await api(`/tracking/sessions/${sessionId}/online`, "POST", { reason: text });
      if (mode === "dispute") await api(`/tracking/sessions/${sessionId}/dispute`, "POST", { reason: text });
      if (mode === "incident") {
        const r = await api<{ detail: string }>(`/tracking/sessions/${sessionId}/incident`, "POST", { reason: text });
        return r.detail;
      }
    });
  };

  const titles: Record<Mode, string> = {
    start: "Démarrer le cours", finish: "Terminer le cours", online: "Faire ce cours en ligne",
    dispute: "Signaler un problème", incident: "Signaler un incident",
  };

  return (
    <div className="overlay" role="dialog" aria-modal="true" onClick={onClose}>
      <form className="sheet" onSubmit={submit} onClick={(e) => e.stopPropagation()}>
        <h2>{titles[mode]}</h2>
        <p className="muted">{label}</p>
        {mode === "start" && online && <p className="small">Cours en ligne : démarrez quand l'élève a rejoint le Google Meet.</p>}
        {mode === "start" && !online && (
          <Field label="Code de l'élève" hint="L'élève le voit dans son espace. L'heure de début est enregistrée par le serveur.">
            <input className="pin-input" inputMode="numeric" maxLength={4} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} required autoFocus />
          </Field>
        )}
        {mode === "finish" && (
          <>
            <details className="copilot">
              <summary>Rédiger avec l'assistant</summary>
              <div className="composer with-mic">
                <VoiceButton onText={(t) => setNotes((n) => (n ? `${n}\n${t}` : t))} />
                <textarea rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Notes rapides : notions vues, exercices, devoirs, remarques…" />
                <button type="button" className="secondary" disabled={drafting || notes.trim().length < 10} onClick={draft}>{drafting ? "…" : "Remplir"}</button>
              </div>
              {draftNote && <p className="small muted">{draftNote}</p>}
            </details>
            <Field label="Notions et chapitres abordés"><textarea rows={2} value={report.chapters} onChange={(e) => setReport({ ...report, chapters: e.target.value })} required /></Field>
            <Field label="Exercices réalisés"><textarea rows={2} value={report.exercises} onChange={(e) => setReport({ ...report, exercises: e.target.value })} required /></Field>
            <fieldset className="chips">
              <legend>Participation de l'élève</legend>
              {[1, 2, 3, 4, 5].map((n) => (
                <button type="button" key={n} className={report.participation === n ? "chip on" : "chip"} onClick={() => setReport({ ...report, participation: n })}>{n}</button>
              ))}
            </fieldset>
            <Field label="Devoirs à faire"><textarea rows={2} value={report.homework} onChange={(e) => setReport({ ...report, homework: e.target.value })} /></Field>
            <Field label="Recommandation pour la suite"><textarea rows={2} value={report.recommendation} onChange={(e) => setReport({ ...report, recommendation: e.target.value })} /></Field>
          </>
        )}
        {mode === "online" && (
          <>
            <p className="small">Réservé aux empêchements graves. Le cours se fait sur Google Meet ; un assistant (Fireflies) l'enregistre et envoie un compte rendu à vous, au tuteur et à Teachers. En confirmant, vous acceptez cet enregistrement.</p>
            <Field label="Empêchement"><textarea rows={3} value={text} onChange={(e) => setText(e.target.value)} required minLength={10} /></Field>
          </>
        )}
        {(mode === "dispute" || mode === "incident") && (
          <Field label="Que s'est-il passé ?" hint="Transmis au service Teachers, qui vous recontacte.">
            <textarea rows={4} value={text} onChange={(e) => setText(e.target.value)} required minLength={10} />
          </Field>
        )}
        <ErrorNote message={error} />
        <button className="primary" disabled={busy || (mode === "finish" && !report.participation)}>
          {mode === "start" ? "Démarrer" : mode === "finish" ? "Terminer et envoyer le compte rendu" : "Envoyer"}
        </button>
        <button type="button" className="secondary" onClick={onClose}>Retour</button>
      </form>
    </div>
  );
}

interface Detail {
  id: number; subject: string; learner: string; tutor: string; status: string; status_label: string; mode: string;
  meeting_url: string; scheduled_start: string; actual_start: string | null; actual_end: string | null;
  duration_minutes: number | null; deferred_validation: boolean; confirm_deadline: string | null; can_confirm: boolean;
  report: { chapters: string; exercises: string; participation: number; homework: string; recommendation: string } | null;
}

/** Détail d'une séance : horaires réels, durée, compte rendu ; confirmation ou contestation par le parent. */
export function SessionDetailPage() {
  const { sessionId } = useParams();
  const role = loadSession()?.role;
  const [d, setD] = useState<Detail | null>(null);
  const [dialog, setDialog] = useState<Mode | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const load = () => api<Detail>(`/tracking/sessions/${sessionId}`).then(setD).catch(() => {});
  useEffect(() => void load(), [sessionId]);
  const back = role === "parent" ? "/parent/calendrier" : role === "tutor" ? "/tuteur" : "/eleve";

  if (!d) return <Shell title="Séance">{null}</Shell>;
  return (
    <Shell title={`${d.subject} · ${d.learner}`}>
      <Link to={back} className="small">← Retour</Link>
      <div className="card times">
        <span className={`badge ${d.status === "confirmed" ? "ok" : d.status === "disputed" ? "ko" : "wait"}`}>{d.status_label}</span>
        <p className="when">{day(d.scheduled_start)}</p>
        <div className="time-grid">
          <div><span className="small muted">Début</span><strong>{hour(d.actual_start)}</strong></div>
          <div><span className="small muted">Fin</span><strong>{hour(d.actual_end)}</strong></div>
          <div><span className="small muted">Durée</span><strong>{dur(d.duration_minutes)}</strong></div>
        </div>
        <p className="small muted">Heures enregistrées par le serveur{d.deferred_validation ? " · validation différée (saisi hors ligne)" : ""}. Tuteur : {d.tutor}.</p>
        {d.meeting_url && <a className="primary block" href={d.meeting_url} target="_blank" rel="noopener">Rejoindre le cours en ligne</a>}
      </div>
      {d.report ? (
        <div className="card report">
          <h3>Compte rendu</h3>
          <p><strong>Notions :</strong> {d.report.chapters}</p>
          <p><strong>Exercices :</strong> {d.report.exercises}</p>
          <p><strong>Participation :</strong> {"●".repeat(d.report.participation)}{"○".repeat(5 - d.report.participation)}</p>
          {d.report.homework && <p><strong>Devoirs :</strong> {d.report.homework}</p>}
          {d.report.recommendation && <p><strong>Pour la suite :</strong> {d.report.recommendation}</p>}
        </div>
      ) : (
        <p className="muted">Le compte rendu arrive à la fin du cours.</p>
      )}
      {msg && <p className="notice">{msg}</p>}
      {d.can_confirm && (
        <div className="actions-col">
          <p className="small muted">Sans réponse avant le {d.confirm_deadline ? new Date(d.confirm_deadline).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" }) : "délai"}, la séance est confirmée automatiquement.</p>
          <button className="primary" onClick={async () => { setD(await api<Detail>(`/tracking/sessions/${d.id}/confirm`, "POST")); }}>Confirmer la séance</button>
          <button className="secondary" onClick={() => setDialog("dispute")}>Signaler un problème</button>
        </div>
      )}
      {role !== "learner" && ["started", "completed", "confirmed"].includes(d.status) && (
        <button className="link danger" onClick={() => setDialog("incident")}>Signaler un incident</button>
      )}
      {dialog && (
        <SessionActionDialog sessionId={d.id} label={`${d.subject} · ${day(d.scheduled_start)}`} mode={dialog}
          onClose={() => setDialog(null)} onDone={(m) => { setDialog(null); setMsg(m ?? null); load(); }} />
      )}
    </Shell>
  );
}

/** Code du jour, affiché en grand chez l'élève (et chez le parent en secours). */
export function TodayCodes({ who }: { who: "learner" | "parent" }) {
  const [codes, setCodes] = useState<{ session_id: number; subject: string; learner: string; start: string; code: string }[]>([]);
  useEffect(() => void api<typeof codes>(who === "learner" ? "/tracking/codes" : "/tracking/parent/codes").then(setCodes).catch(() => {}), [who]);
  if (!codes.length) return null;
  return (
    <div className="card code-card">
      <span className="small">{who === "learner" ? "Code du cours d'aujourd'hui : donne-le à ton tuteur à son arrivée" : "Codes du jour (si l'enfant n'a pas son téléphone)"}</span>
      {codes.map((c) => (
        <div key={c.session_id} className="code-row">
          <span>{who === "parent" ? `${c.learner} · ` : ""}{c.subject} · {hour(c.start)}</span>
          <strong className="code">{c.code}</strong>
        </div>
      ))}
    </div>
  );
}
