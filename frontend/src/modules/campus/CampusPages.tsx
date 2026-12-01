/** Lot 7 : espace étudiant (M32), assistant d'étude (M41), copilote tuteur (M43). */
import { FormEvent, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { ErrorNote, Field, HelpButton, Shell } from "../../components/ui";
import { api, ApiError, formatXaf, upload } from "../../lib/api";
import { loadSession } from "../../lib/session";
import { speak, VoiceButton } from "../contests/ContestPages";

const msg = (e: unknown) => (e instanceof ApiError ? e.message : "Erreur.");

interface Profile {
  first_name: string;
  university: string;
  program: string;
  year: string;
  year_label: string;
  city_id: number | null;
  complete: boolean;
}

interface ServiceReq {
  id: number;
  kind_label: string;
  title: string;
  description: string;
  status: string;
  status_label: string;
  quote_amount_xaf: number | null;
  quote_note: string;
  tutor: string | null;
  pending_proof: boolean;
}

interface Method { id: number; label: string; account_number: string; beneficiary_name: string; steps: string[] }

const YEARS: [string, string][] = [
  ["prepa", "Classe préparatoire"], ["bts1", "BTS / HND 1re année"], ["bts2", "BTS / HND 2e année"],
  ["l1", "Licence 1"], ["l2", "Licence 2"], ["l3", "Licence 3"], ["m1", "Master 1"], ["m2", "Master 2"],
  ["doc", "Doctorat"], ["other", "Autre"],
];

export function StudentHome() {
  const [me, setMe] = useState<Profile | null>(null);
  const [reqs, setReqs] = useState<ServiceReq[]>([]);
  const [creating, setCreating] = useState(false);
  const [paying, setPaying] = useState<ServiceReq | null>(null);
  const [error, setError] = useState<string | null>(null);
  const reload = () => {
    api<Profile>("/campus/me").then(setMe).catch(() => {});
    api<ServiceReq[]>("/campus/requests").then(setReqs).catch(() => {});
  };
  useEffect(reload, []);

  const act = async (r: ServiceReq, what: "accept" | "decline" | "cancel") => {
    setError(null);
    try {
      await api(`/campus/requests/${r.id}/${what}`, "POST", {});
      reload();
    } catch (e) {
      setError(msg(e));
    }
  };

  return (
    <Shell title={me ? `Bonjour ${me.first_name}` : "Espace étudiant"}>
      {me && !me.complete && <ProfileForm me={me} onSaved={setMe} />}
      <div className="quick-links">
        <Link to="/concours" className="card quick">Concours</Link>
        <Link to="/etudiant/assistant" className="card quick">Assistant d'étude</Link>
      </div>
      <section>
        <div className="section-head">
          <h2>Mes demandes</h2>
          {me?.complete && !creating && <button className="secondary" onClick={() => setCreating(true)}>+ Nouvelle demande</button>}
        </div>
        {creating && <NewRequestForm onDone={() => { setCreating(false); reload(); }} onCancel={() => setCreating(false)} />}
        <ErrorNote message={error} />
        {reqs.length === 0 && !creating && <p className="muted">Préparation de concours, soutien en cours, mémoire, informatique… Décrivez votre besoin, nous vous envoyons un devis.</p>}
        <ul className="list">
          {reqs.map((r) => (
            <li key={r.id} className="card">
              <div className="section-head"><strong>{r.title}</strong><span className="badge">{r.status_label}</span></div>
              <p className="small muted">{r.kind_label}{r.tutor ? ` · avec ${r.tutor}` : ""}</p>
              {r.quote_amount_xaf !== null && (
                <p className="small">Devis : <strong>{formatXaf(r.quote_amount_xaf)}</strong>{r.quote_note ? ` — ${r.quote_note}` : ""}</p>
              )}
              {r.status === "quoted" && (
                <div className="row">
                  <button className="primary" onClick={() => act(r, "accept")}>Accepter le devis</button>
                  <button className="secondary" onClick={() => act(r, "decline")}>Refuser</button>
                </div>
              )}
              {r.status === "accepted" && (r.pending_proof
                ? <p className="notice small">Paiement en cours de vérification.</p>
                : <button className="primary block" onClick={() => setPaying(r)}>Payer</button>)}
              {["new", "quoted", "accepted"].includes(r.status) && (
                <button className="link small" onClick={() => act(r, "cancel")}>Annuler la demande</button>
              )}
            </li>
          ))}
        </ul>
      </section>
      {me?.complete && <p className="small muted">{me.university} · {me.year_label}{me.program ? ` · ${me.program}` : ""}</p>}
      {paying && <PaySheet req={paying} onClose={() => setPaying(null)} onDone={() => { setPaying(null); reload(); }} />}
      <HelpButton />
    </Shell>
  );
}

function ProfileForm({ me, onSaved }: { me: Profile; onSaved: (p: Profile) => void }) {
  const [form, setForm] = useState({ university: me.university, program: me.program, year: me.year });
  const [error, setError] = useState<string | null>(null);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    try {
      onSaved(await api<Profile>("/campus/me", "PATCH", form));
    } catch (err) {
      setError(msg(err));
    }
  };
  return (
    <form className="card" onSubmit={submit}>
      <h2>Mon parcours</h2>
      <Field label="Université / école"><input required value={form.university} onChange={(e) => setForm({ ...form, university: e.target.value })} placeholder="Université de Douala" /></Field>
      <Field label="Filière"><input value={form.program} onChange={(e) => setForm({ ...form, program: e.target.value })} placeholder="Économie, Génie civil…" /></Field>
      <Field label="Niveau">
        <select required value={form.year} onChange={(e) => setForm({ ...form, year: e.target.value })}>
          <option value="" disabled>Choisir…</option>
          {YEARS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      </Field>
      <ErrorNote message={error} />
      <button className="primary block">Enregistrer</button>
    </form>
  );
}

function NewRequestForm({ onDone, onCancel }: { onDone: () => void; onCancel: () => void }) {
  const [kinds, setKinds] = useState<{ value: string; label: string }[]>([]);
  const [form, setForm] = useState({ kind: "", title: "", description: "", subject: "", mode: "either" });
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { api<{ value: string; label: string }[]>("/campus/kinds").then(setKinds).catch(() => {}); }, []);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await api("/campus/requests", "POST", form);
      onDone();
    } catch (err) {
      setError(msg(err));
    }
  };
  return (
    <form className="card" onSubmit={submit}>
      <Field label="Service">
        <select required value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value })}>
          <option value="" disabled>Choisir…</option>
          {kinds.map((k) => <option key={k.value} value={k.value}>{k.label}</option>)}
        </select>
      </Field>
      <Field label="Objet"><input required minLength={5} maxLength={150} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} /></Field>
      <Field label="Matière / domaine"><input value={form.subject} onChange={(e) => setForm({ ...form, subject: e.target.value })} /></Field>
      <Field label="Votre besoin" hint="Niveau, échéance, ce qui bloque…"><textarea required minLength={20} rows={4} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field>
      <Field label="Où ?">
        <select value={form.mode} onChange={(e) => setForm({ ...form, mode: e.target.value })}>
          <option value="either">Peu importe</option><option value="home">À domicile</option><option value="online">En ligne</option>
        </select>
      </Field>
      <ErrorNote message={error} />
      <div className="row"><button className="primary">Envoyer</button><button type="button" className="secondary" onClick={onCancel}>Annuler</button></div>
    </form>
  );
}

function PaySheet({ req, onClose, onDone }: { req: ServiceReq; onClose: () => void; onDone: () => void }) {
  const [methods, setMethods] = useState<Method[]>([]);
  const [method, setMethod] = useState<Method | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { api<Method[]>("/campus/payment-methods").then((m) => { setMethods(m); setMethod(m[0] ?? null); }).catch(() => {}); }, []);
  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!method) return;
    const form = new FormData(e.currentTarget);
    form.set("method_id", String(method.id));
    setBusy(true);
    setError(null);
    try {
      await upload(`/campus/requests/${req.id}/proofs`, form);
      onDone();
    } catch (err) {
      setError(msg(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="overlay" role="dialog" aria-modal="true" onClick={onClose}>
      <form className="sheet pay" onSubmit={submit} onClick={(e) => e.stopPropagation()}>
        <h2>Payer « {req.title} »</h2>
        <p className="amount">{formatXaf(req.quote_amount_xaf ?? 0)}</p>
        <div className="chips">
          {methods.map((m) => <button type="button" key={m.id} className={method?.id === m.id ? "chip on" : "chip"} onClick={() => setMethod(m)}>{m.label}</button>)}
        </div>
        {method && (
          <div className="card">
            <p><strong>{method.account_number}</strong> · {method.beneficiary_name}</p>
            <ol className="small">{method.steps.map((s, i) => <li key={i}>{s}</li>)}</ol>
          </div>
        )}
        <Field label="Montant envoyé (FCFA)"><input name="amount" inputMode="numeric" required defaultValue={req.quote_amount_xaf ?? ""} /></Field>
        <Field label="ID de transaction (facultatif)"><input name="transaction_ref" /></Field>
        <Field label="Capture d'écran du paiement"><input name="file" type="file" accept="image/png,image/jpeg,application/pdf" required /></Field>
        <ErrorNote message={error} />
        <button className="primary block" disabled={busy}>{busy ? "Envoi…" : "Envoyer la preuve"}</button>
      </form>
    </div>
  );
}

// --- Assistant d'étude (élève avec accord parental, étudiant) ---------------------------

interface StudyMsg { id: number; subject: string | null; chapter: string; question: string; answer: string }

export function StudyAssistantPage() {
  const role = loadSession()?.role;
  const [status, setStatus] = useState<{ enabled: boolean; subjects: { id: number; name: string }[] } | null>(null);
  const [items, setItems] = useState<StudyMsg[]>([]);
  const [subjectId, setSubjectId] = useState<number | "">("");
  const [chapter, setChapter] = useState("");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [readAloud, setReadAloud] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => {
    api<typeof status>("/tutoring-ai/study/status").then(setStatus).catch(() => {});
    api<StudyMsg[]>("/tutoring-ai/study").then(setItems).catch(() => {});
  }, []);
  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth" }); }, [items.length]);

  const ask = async (question: string, viaVoice = false) => {
    if (!question.trim()) return;
    setBusy(true);
    setError(null);
    setText("");
    try {
      const r = await api<StudyMsg>("/tutoring-ai/study", "POST", {
        question, subject_id: subjectId || null, chapter, via_voice: viaVoice,
      });
      setItems((x) => [...x, r]);
      if (readAloud || viaVoice) speak(r.answer);
    } catch (e) {
      setError(msg(e));
      setText(question);
    } finally {
      setBusy(false);
    }
  };

  const back = role === "student" ? "/etudiant" : "/eleve";
  if (status && !status.enabled) {
    return (
      <Shell title="Mon assistant">
        <Link to={back} className="small">← Retour</Link>
        <div className="card placeholder">L'assistant n'est pas encore activé. Demande à ton parent de l'activer dans son espace (Suivi et progression).</div>
      </Shell>
    );
  }
  return (
    <Shell title="Mon assistant">
      <Link to={back} className="small">← Retour</Link>
      <p className="small muted">Il t'aide à comprendre et à trouver toi-même : il ne fait pas les devoirs à ta place.</p>
      <div className="row">
        <select value={subjectId} onChange={(e) => setSubjectId(e.target.value ? +e.target.value : "")}>
          <option value="">Matière…</option>
          {status?.subjects.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </select>
        <input placeholder="Notion (ex. Limites)" value={chapter} onChange={(e) => setChapter(e.target.value)} maxLength={120} />
      </div>
      <div className="chat">
        {items.map((m) => (
          <div key={m.id} className="pair">
            <div className="bubble mine">{m.question}</div>
            <div className="bubble admin"><span className="text">{m.answer}</span>
              <button className="link small" onClick={() => speak(m.answer)}>🔊 Écouter</button></div>
          </div>
        ))}
        <div ref={end} />
      </div>
      <ErrorNote message={error} />
      <label className="check small"><input type="checkbox" checked={readAloud} onChange={(e) => setReadAloud(e.target.checked)} /> Lire les réponses à voix haute</label>
      <form className="composer with-mic" onSubmit={(e) => { e.preventDefault(); ask(text); }}>
        <VoiceButton onText={(t) => ask(t, true)} disabled={busy} />
        <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Ta question…" maxLength={1500} />
        <button className="primary" disabled={busy || !text.trim()}>{busy ? "…" : "Envoyer"}</button>
      </form>
    </Shell>
  );
}

/** Interrupteur parental pour l'assistant de l'enfant. */
export function AiConsentToggle({ learnerId, firstName }: { learnerId: string | number; firstName: string }) {
  const [enabled, setEnabled] = useState<boolean | null>(null);
  useEffect(() => {
    api<{ enabled: boolean }>(`/tutoring-ai/parent/learners/${learnerId}/consent`).then((r) => setEnabled(r.enabled)).catch(() => {});
  }, [learnerId]);
  if (enabled === null) return null;
  const toggle = async () => {
    const r = await api<{ enabled: boolean }>(`/tutoring-ai/parent/learners/${learnerId}/consent`, "PUT", { enabled: !enabled });
    setEnabled(r.enabled);
  };
  return (
    <div className="card">
      <div className="section-head">
        <strong>Assistant d'étude IA</strong>
        <button className={enabled ? "secondary small-btn" : "primary small-btn"} onClick={toggle}>{enabled ? "Désactiver" : "Activer"}</button>
      </div>
      <p className="small muted">
        {enabled ? `${firstName} peut poser ses questions de cours. ` : `Permet à ${firstName} de poser ses questions de cours entre les séances. `}
        L'assistant guide sans donner les réponses des devoirs ; les notions qui bloquent sont signalées au tuteur. Nombre de questions limité par jour.
      </p>
    </div>
  );
}

// --- Tuteur : missions étudiantes, générateur d'exercices ---------------------------------

export function TutorStudentMissionsPage() {
  const [rows, setRows] = useState<{ id: number; kind_label: string; title: string; description: string; subject: string; mode: string; status_label: string; student: string; university: string; year: string }[]>([]);
  useEffect(() => { api<typeof rows>("/campus/tutor/requests").then(setRows).catch(() => {}); }, []);
  return (
    <Shell title="Missions étudiantes">
      <Link to="/tuteur" className="small">← Retour</Link>
      {rows.length === 0 && <div className="card placeholder">Aucune mission étudiante pour l'instant.</div>}
      <ul className="list">
        {rows.map((r) => (
          <li key={r.id} className="card">
            <div className="section-head"><strong>{r.title}</strong><span className="badge">{r.status_label}</span></div>
            <p className="small muted">{r.kind_label} · {r.student} · {r.university} {r.year} · {r.mode}</p>
            <p className="small">{r.description}</p>
          </li>
        ))}
      </ul>
      <p className="small muted">L'organisation des rendez-vous passe par l'administration (Messages).</p>
    </Shell>
  );
}

export function ExerciseGenerator({ subjects }: { subjects: { subject_id: number; subject: string; level_id: number; level: string }[] }) {
  const targets = Array.from(new Map(subjects.map((a) => [`${a.subject_id}-${a.level_id}`, a])).values());
  const [key, setKey] = useState("");
  const [chapter, setChapter] = useState("");
  const [count, setCount] = useState(5);
  const [difficulty, setDifficulty] = useState("moyen");
  const [out, setOut] = useState<{ text: string; source: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const t = targets.find((x) => `${x.subject_id}-${x.level_id}` === key);
    if (!t) return;
    setBusy(true);
    setError(null);
    try {
      setOut(await api("/tutoring-ai/copilot/exercises", "POST", { subject_id: t.subject_id, level_id: t.level_id, chapter, count, difficulty }));
    } catch (err) {
      setError(msg(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <form className="card" onSubmit={submit}>
        <h2>Générer des exercices</h2>
        <Field label="Matière et classe">
          <select required value={key} onChange={(e) => setKey(e.target.value)}>
            <option value="" disabled>Choisir…</option>
            {targets.map((t) => <option key={`${t.subject_id}-${t.level_id}`} value={`${t.subject_id}-${t.level_id}`}>{t.subject} · {t.level}</option>)}
          </select>
        </Field>
        <Field label="Notion"><input required value={chapter} onChange={(e) => setChapter(e.target.value)} placeholder="Suites numériques" /></Field>
        <div className="row">
          <Field label="Nombre"><input type="number" min={1} max={15} value={count} onChange={(e) => setCount(+e.target.value)} /></Field>
          <Field label="Difficulté">
            <select value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>
              <option value="facile">Facile</option><option value="moyen">Moyen</option><option value="difficile">Difficile</option>
            </select>
          </Field>
        </div>
        <ErrorNote message={error} />
        <button className="primary block" disabled={busy}>{busy ? "Rédaction…" : "Générer"}</button>
      </form>
      {out && (
        <div className="card">
          <p className="small muted">{out.source === "ai" ? "Proposé par l'IA — relisez avant de donner aux élèves." : "Tiré de la banque de questions Teachers."}</p>
          <pre className="exercises">{out.text}</pre>
          <button className="secondary" onClick={() => navigator.clipboard?.writeText(out.text)}>Copier</button>
        </div>
      )}
    </>
  );
}
