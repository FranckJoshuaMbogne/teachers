import { FormEvent, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

import { ErrorNote, Field, Shell } from "../../components/ui";
import { api, ApiError, Choice, Option, upload } from "../../lib/api";
import { saveSession } from "../../lib/session";

interface Choices {
  diplomas: Choice[];
  cycles: Choice[];
  document_kinds: Choice[];
}

export interface Application {
  validation_status: string;
  rejection_reason: string;
  probation_until: string | null;
  documents: { id: number; kind_label: string; original_name: string; status: string; status_label: string; review_note: string }[];
  skills: { subject: string; cycle: string; validated: boolean }[];
  missing: string[];
  document_kinds: Choice[];
}

type Skill = { subject_id: number; cycle: string };

export function ApplyPage() {
  const navigate = useNavigate();
  const [choices, setChoices] = useState<Choices | null>(null);
  const [cities, setCities] = useState<Option[]>([]);
  const [hoods, setHoods] = useState<Option[]>([]);
  const [subjects, setSubjects] = useState<Option[]>([]);
  const [cityId, setCityId] = useState("");
  const [hoodIds, setHoodIds] = useState<number[]>([]);
  const [skills, setSkills] = useState<Skill[]>([]);
  const [cycle, setCycle] = useState("upper_secondary");
  const [form, setForm] = useState({ first_name: "", last_name: "", phone: "", email: "", highest_diploma: "", field_of_study: "", experience_years: "0", current_occupation: "", motivation: "" });
  const [step, setStep] = useState<"form" | "otp" | "pin">("form");
  const [code, setCode] = useState("");
  const [pin, setPin] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<Choices>("/recruitment/choices").then(setChoices);
    api<Option[]>("/referential/cities").then(setCities);
    Promise.all([api<Option[]>("/referential/subjects?subsystem=FR"), api<Option[]>("/referential/subjects?subsystem=EN")]).then(([fr, en]) => {
      const seen = new Map<number, Option>();
      // Nom francophone en priorité ; les matières propres à l'anglophone gardent leur nom anglais.
      [...en, ...fr].forEach((s) => seen.set(s.id, s));
      setSubjects([...seen.values()].sort((a, b) => a.name.localeCompare(b.name)));
    });
  }, []);
  useEffect(() => {
    if (cityId) api<Option[]>(`/referential/neighborhoods?city_id=${cityId}`).then(setHoods);
    setHoodIds([]);
  }, [cityId]);

  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setForm({ ...form, [k]: e.target.value });
  const has = (s: Skill) => skills.some((x) => x.subject_id === s.subject_id && x.cycle === s.cycle);
  const toggleSkill = (subject_id: number) => {
    const s = { subject_id, cycle };
    setSkills(has(s) ? skills.filter((x) => !(x.subject_id === subject_id && x.cycle === cycle)) : [...skills, s]);
  };
  const cycleLabel = (c: string) => choices?.cycles.find((x) => x.code === c)?.label ?? c;
  const subjectName = (id: number) => subjects.find((s) => s.id === id)?.name ?? "";

  const run = async (fn: () => Promise<void>) => {
    setError(null);
    setBusy(true);
    try {
      await fn();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Erreur.");
    } finally {
      setBusy(false);
    }
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    run(async () => {
      await api("/recruitment/apply", "POST", { ...form, experience_years: Number(form.experience_years), neighborhood_ids: hoodIds, skills });
      setStep("otp");
    });
  };
  const confirm = (e: FormEvent) => {
    e.preventDefault();
    run(async () => {
      const r = await api<{ token: string; role: "tutor"; display_name: string; pin: string }>("/recruitment/confirm-phone", "POST", { phone: form.phone, code });
      saveSession({ token: r.token, role: r.role, displayName: r.display_name });
      setPin(r.pin);
      setStep("pin");
    });
  };

  if (step === "pin")
    return (
      <Shell title="Votre PIN">
        <div className="card form">
          <p>Votre compte est vérifié. Voici votre PIN de connexion : notez-le, il ne sera plus affiché.</p>
          <p className="big-pin">{pin}</p>
          <p className="small muted">Prochaine étape : envoyer votre pièce d'identité et vos diplômes.</p>
          <button className="primary" onClick={() => navigate("/tuteur", { replace: true })}>
            Continuer
          </button>
        </div>
      </Shell>
    );

  if (step === "otp")
    return (
      <Shell title="Vérification" onLogout={false}>
        <form onSubmit={confirm} className="card form">
          <p>Saisissez le code à 6 chiffres envoyé à {form.email}. Pensez à regarder dans les courriers indésirables.</p>
          <Field label="Code reçu par e-mail">
            <input inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} onChange={(e) => setCode(e.target.value)} required />
          </Field>
          <ErrorNote message={error} />
          <button className="primary" disabled={busy}>Vérifier</button>
        </form>
      </Shell>
    );

  return (
    <Shell title="Devenir tuteur" onLogout={false}>
      <p className="lead">Enseignez près de chez vous. Chaque candidature est vérifiée : pièces, entretien et test.</p>
      <form onSubmit={submit} className="card form">
        <h3>Vous</h3>
        <div className="row">
          <Field label="Prénom"><input value={form.first_name} onChange={set("first_name")} required /></Field>
          <Field label="Nom"><input value={form.last_name} onChange={set("last_name")} required /></Field>
        </div>
        <Field label="Téléphone"><input inputMode="tel" value={form.phone} onChange={set("phone")} required /></Field>
        <Field label="E-mail" hint="Un code de vérification vous sera envoyé à cette adresse."><input type="email" value={form.email} onChange={set("email")} required /></Field>

        <h3>Parcours</h3>
        <Field label="Diplôme le plus élevé">
          <select value={form.highest_diploma} onChange={set("highest_diploma")} required>
            <option value="">—</option>
            {choices?.diplomas.map((d) => <option key={d.code} value={d.code}>{d.label}</option>)}
          </select>
        </Field>
        <div className="row">
          <Field label="Domaine d'études"><input value={form.field_of_study} onChange={set("field_of_study")} /></Field>
          <Field label="Années d'expérience"><input inputMode="numeric" value={form.experience_years} onChange={set("experience_years")} /></Field>
        </div>
        <Field label="Occupation actuelle"><input value={form.current_occupation} onChange={set("current_occupation")} placeholder="Enseignant, étudiant en master…" /></Field>

        <h3>Où enseignez-vous ?</h3>
        <Field label="Ville">
          <select value={cityId} onChange={(e) => setCityId(e.target.value)} required>
            <option value="">—</option>
            {cities.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </Field>
        {hoods.length > 0 && (
          <fieldset className="chips">
            <legend>Quartiers où vous pouvez vous déplacer</legend>
            {hoods.map((h) => (
              <button type="button" key={h.id} className={hoodIds.includes(h.id) ? "chip on" : "chip"}
                onClick={() => setHoodIds((ids) => (ids.includes(h.id) ? ids.filter((x) => x !== h.id) : [...ids, h.id]))}>
                {h.name}
              </button>
            ))}
          </fieldset>
        )}

        <h3>Que enseignez-vous ?</h3>
        <Field label="Niveau">
          <div className="segmented">
            {choices?.cycles.map((c) => (
              <button type="button" key={c.code} className={cycle === c.code ? "on" : ""} onClick={() => setCycle(c.code)}>{c.label}</button>
            ))}
          </div>
        </Field>
        <fieldset className="chips">
          <legend>Matières pour ce niveau</legend>
          {subjects.map((s) => (
            <button type="button" key={s.id} className={has({ subject_id: s.id, cycle }) ? "chip on" : "chip"} onClick={() => toggleSkill(s.id)}>
              {s.name}
            </button>
          ))}
        </fieldset>
        {skills.length > 0 && (
          <p className="small muted">Sélection : {skills.map((s) => `${subjectName(s.subject_id)} (${cycleLabel(s.cycle)})`).join(" · ")}</p>
        )}
        <Field label="Pourquoi Teachers ? (facultatif)"><textarea rows={3} value={form.motivation} onChange={set("motivation")} /></Field>
        <ErrorNote message={error} />
        <button className="primary" disabled={busy || !skills.length || !hoodIds.length}>Envoyer ma candidature</button>
      </form>
    </Shell>
  );
}

const STATUS_CLASS: Record<string, string> = { accepted: "ok", rejected: "ko", pending: "wait" };

export function ApplicationPanel({ app, onChange }: { app: Application; onChange: (a: Application) => void }) {
  const [kind, setKind] = useState("id_card");
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const send = async (e: FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setError(null);
    setBusy(true);
    const fd = new FormData();
    fd.append("kind", kind);
    fd.append("file", file);
    try {
      onChange(await upload<Application>("/recruitment/me/documents", fd));
      setFile(null);
      (e.target as HTMLFormElement).reset();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Envoi impossible.");
    } finally {
      setBusy(false);
    }
  };

  if (app.validation_status === "rejected")
    return (
      <div className="card">
        <strong>Candidature non retenue</strong>
        <p>{app.rejection_reason}</p>
        <p className="small muted">Pour toute question, contactez le service Teachers.</p>
      </div>
    );

  return (
    <section>
      <h2>Ma candidature</h2>
      {app.missing.length > 0 && (
        <div className="card">
          <strong>Avant validation</strong>
          <ul className="steps">
            {app.missing.map((m) => <li key={m}>{m}</li>)}
          </ul>
        </div>
      )}
      <h3 className="sub">Mes pièces</h3>
      <ul className="list">
        {app.documents.map((d) => (
          <li key={d.id} className="card doc-row">
            <div>
              <strong>{d.kind_label}</strong>
              <span className="small muted">{d.original_name}</span>
              {d.review_note && <span className="small">{d.review_note}</span>}
            </div>
            <span className={`badge ${STATUS_CLASS[d.status]}`}>{d.status_label}</span>
          </li>
        ))}
      </ul>
      <form onSubmit={send} className="card form" style={{ marginTop: "0.75rem" }}>
        <Field label="Type de pièce">
          <select value={kind} onChange={(e) => setKind(e.target.value)}>
            {app.document_kinds.map((k) => <option key={k.code} value={k.code}>{k.label}</option>)}
          </select>
        </Field>
        <Field label="Fichier" hint="PDF, JPG ou PNG, 10 Mo maximum. Une photo nette suffit.">
          <input type="file" accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/*" onChange={(e) => setFile(e.target.files?.[0] ?? null)} required />
        </Field>
        <ErrorNote message={error} />
        <button className="primary" disabled={busy || !file}>Envoyer la pièce</button>
      </form>
      <h3 className="sub">Mes matières</h3>
      <ul className="list">
        {app.skills.map((s) => (
          <li key={s.subject + s.cycle} className="card doc-row">
            <span>{s.subject} · {s.cycle}</span>
            <span className={`badge ${s.validated ? "ok" : "wait"}`}>{s.validated ? "Validée" : "À valider"}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
