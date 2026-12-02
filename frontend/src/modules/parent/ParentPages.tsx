import { FormEvent, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { ErrorNote, Field, PinReveal, Shell } from "../../components/ui";
import { NextSessionCard } from "../calendar/CalendarPages";
import { TodayCodes } from "../calendar/SessionActions";
import { api, ApiError, LearnerOut, LevelOpt, Option, ParentOut, SeriesOpt } from "../../lib/api";

const PAYMENT_METHODS = [
  { code: "orange_money", label: "Orange Money" },
  { code: "mtn_momo", label: "MTN Mobile Money" },
  { code: "wave", label: "Wave" },
];

export function ParentDashboard() {
  const [parent, setParent] = useState<ParentOut | null>(null);
  const [learners, setLearners] = useState<LearnerOut[]>([]);
  const [adding, setAdding] = useState(false);
  const [reveal, setReveal] = useState<{ matricule: string; pin: string } | null>(null);

  const reload = () => {
    api<ParentOut>("/parent/me").then(setParent).catch(() => {});
    api<LearnerOut[]>("/parent/learners").then(setLearners).catch(() => {});
  };
  useEffect(reload, []);

  return (
    <Shell title={parent ? `Bonjour ${parent.first_name}` : "Espace parent"}>
      {parent?.validation_status === "pending" && (
        <p className="notice">Votre compte est en cours de validation par Teachers. Vous pouvez déjà inscrire vos enfants.</p>
      )}

      <TodayCodes who="parent" />
      <div className="quick-links">
        <Link to="/parent/calendrier" className="card quick">Calendrier</Link>
        <Link to="/parent/paiements" className="card quick">Paiements</Link>
        <Link to="/concours" className="card quick">Concours</Link>
      </div>
      <section>
        <div className="section-head">
          <h2>Prochain cours</h2>
          <Link to="/parent/calendrier" className="small">Calendrier →</Link>
        </div>
        <NextSessionCard who="parent" />
      </section>

      <section>
        <div className="section-head">
          <h2>Mes enfants</h2>
          {!adding && (
            <button className="secondary" onClick={() => setAdding(true)}>
              + Ajouter un enfant
            </button>
          )}
        </div>
        {adding && (
          <AddLearnerForm
            onCancel={() => setAdding(false)}
            onCreated={(lr, pin) => {
              setAdding(false);
              setReveal({ matricule: lr.matricule, pin });
              reload();
            }}
          />
        )}
        {learners.length === 0 && !adding && <p className="muted">Aucun enfant inscrit pour l'instant.</p>}
        <ul className="list">
          {learners.map((lr) => (
            <li key={lr.id} className="card learner">
              <div>
                <strong>
                  {lr.first_name} {lr.last_name}
                </strong>
                <span className="muted">
                  {lr.level}
                  {lr.series ? ` ${lr.series}` : ""} · matricule {lr.matricule}
                </span>
              </div>
              <p className="small">{lr.subjects.join(", ") || "Matières à préciser"}</p>
              <p className="small muted">
                {lr.tutors.length ? `Tuteur(s) : ${lr.tutors.join(", ")}` : "Tuteur en cours d'affectation"}
              </p>
              <Link className="secondary small-btn inline" to={`/parent/enfant/${lr.id}/diagnostic`}>
                Diagnostic et niveau
              </Link>{" "}
              <Link className="secondary small-btn inline" to={`/parent/enfant/${lr.id}/progression`}>
                Suivi et progression
              </Link>{" "}
              <Link className="link small-btn inline" to={`/parent/enfant/${lr.id}/absence`}>
                Signaler une absence
              </Link>
            </li>
          ))}
        </ul>
      </section>

      {parent && <HomeAndPaymentForm parent={parent} onSaved={setParent} />}
      {reveal && <PinReveal {...reveal} onClose={() => setReveal(null)} />}
    </Shell>
  );
}

function AddLearnerForm({ onCancel, onCreated }: { onCancel: () => void; onCreated: (lr: LearnerOut, pin: string) => void }) {
  const [subsystem, setSubsystem] = useState("FR");
  const [levels, setLevels] = useState<LevelOpt[]>([]);
  const [series, setSeries] = useState<SeriesOpt[]>([]);
  const [subjects, setSubjects] = useState<Option[]>([]);
  const [form, setForm] = useState({ first_name: "", last_name: "", sex: "", birth_year: "", level_id: "", series_id: "", school: "", tutoring_mode: "single" });
  const [subjectIds, setSubjectIds] = useState<number[]>([]);
  const [consent, setConsent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const level = levels.find((l) => String(l.id) === form.level_id);

  useEffect(() => {
    api<LevelOpt[]>(`/referential/levels?subsystem=${subsystem}`).then(setLevels);
    api<SeriesOpt[]>(`/referential/series?subsystem=${subsystem}`).then(setSeries);
    setForm((f) => ({ ...f, level_id: "", series_id: "" }));
  }, [subsystem]);

  useEffect(() => {
    if (!form.level_id) return setSubjects([]);
    api<Option[]>(`/referential/subjects?subsystem=${subsystem}&level_id=${form.level_id}`).then(setSubjects);
    setSubjectIds([]);
  }, [subsystem, form.level_id]);

  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setForm({ ...form, [k]: e.target.value });
  const toggle = (id: number) => setSubjectIds((ids) => (ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id]));

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const res = await api<{ learner: LearnerOut; pin: string }>("/parent/learners", "POST", {
        ...form,
        subsystem,
        birth_year: Number(form.birth_year),
        level_id: Number(form.level_id),
        series_id: form.series_id ? Number(form.series_id) : null,
        subject_ids: subjectIds,
        consent,
      });
      onCreated(res.learner, res.pin);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erreur.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="card form">
      <h3>Nouvel enfant</h3>
      <div className="row">
        <Field label="Prénom"><input value={form.first_name} onChange={set("first_name")} required /></Field>
        <Field label="Nom"><input value={form.last_name} onChange={set("last_name")} required /></Field>
      </div>
      <div className="row">
        <Field label="Sexe">
          <select value={form.sex} onChange={set("sex")} required>
            <option value="">—</option>
            <option value="F">Fille</option>
            <option value="M">Garçon</option>
          </select>
        </Field>
        <Field label="Année de naissance">
          <input inputMode="numeric" maxLength={4} value={form.birth_year} onChange={set("birth_year")} required />
        </Field>
      </div>
      <Field label="Sous-système">
        <div className="segmented">
          {[["FR", "Francophone"], ["EN", "Anglophone"]].map(([code, label]) => (
            <button type="button" key={code} className={subsystem === code ? "on" : ""} onClick={() => setSubsystem(code)}>
              {label}
            </button>
          ))}
        </div>
      </Field>
      <div className="row">
        <Field label="Classe">
          <select value={form.level_id} onChange={set("level_id")} required>
            <option value="">—</option>
            {levels.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
          </select>
        </Field>
        {level?.has_series && (
          <Field label="Série">
            <select value={form.series_id} onChange={set("series_id")}>
              <option value="">—</option>
              {series.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </Field>
        )}
      </div>
      <Field label="Établissement (facultatif)"><input value={form.school} onChange={set("school")} /></Field>
      {subjects.length > 0 && (
        <fieldset className="chips">
          <legend>Matières souhaitées</legend>
          {subjects.map((s) => (
            <button type="button" key={s.id} className={subjectIds.includes(s.id) ? "chip on" : "chip"} onClick={() => toggle(s.id)}>
              {s.name}
            </button>
          ))}
        </fieldset>
      )}
      <Field label="Encadrement">
        <select value={form.tutoring_mode} onChange={set("tutoring_mode")}>
          <option value="single">Un seul tuteur pour toutes les matières</option>
          <option value="per_subject">Un tuteur par matière</option>
        </select>
      </Field>
      <label className="check">
        <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
        J'autorise Teachers à créer et utiliser le profil de mon enfant pour organiser et suivre ses cours.
      </label>
      <ErrorNote message={error} />
      <div className="actions">
        <button type="button" className="secondary" onClick={onCancel}>Annuler</button>
        <button className="primary" disabled={busy || !consent}>Inscrire l'enfant</button>
      </div>
    </form>
  );
}

function HomeAndPaymentForm({ parent, onSaved }: { parent: ParentOut; onSaved: (p: ParentOut) => void }) {
  const [cities, setCities] = useState<Option[]>([]);
  const [hoods, setHoods] = useState<Option[]>([]);
  const [cityId, setCityId] = useState(parent.city_id ? String(parent.city_id) : "");
  const [hoodId, setHoodId] = useState(parent.neighborhood_id ? String(parent.neighborhood_id) : "");
  const [address, setAddress] = useState(parent.address_details);
  const [methods, setMethods] = useState<string[]>(parent.preferred_payment_methods);
  const [status, setStatus] = useState<string | null>(null);

  useEffect(() => void api<Option[]>("/referential/cities").then(setCities), []);
  useEffect(() => {
    if (cityId) api<Option[]>(`/referential/neighborhoods?city_id=${cityId}`).then(setHoods);
  }, [cityId]);

  const save = async (e: FormEvent) => {
    e.preventDefault();
    setStatus(null);
    try {
      const updated = await api<ParentOut>("/parent/me", "PATCH", {
        neighborhood_id: hoodId ? Number(hoodId) : null,
        address_details: address,
        preferred_payment_methods: methods,
      });
      onSaved(updated);
      setStatus("Enregistré.");
    } catch (err) {
      setStatus(err instanceof ApiError ? err.message : "Erreur.");
    }
  };

  return (
    <section>
      <h2>Domicile et paiement</h2>
      <form onSubmit={save} className="card form">
        <div className="row">
          <Field label="Ville">
            <select value={cityId} onChange={(e) => { setCityId(e.target.value); setHoodId(""); }}>
              <option value="">—</option>
              {cities.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </Field>
          <Field label="Quartier">
            <select value={hoodId} onChange={(e) => setHoodId(e.target.value)} disabled={!cityId}>
              <option value="">—</option>
              {hoods.map((h) => <option key={h.id} value={h.id}>{h.name}</option>)}
            </select>
          </Field>
        </div>
        <Field label="Précisions d'adresse" hint="Communiquées au tuteur seulement après son affectation.">
          <textarea rows={2} value={address} onChange={(e) => setAddress(e.target.value)} />
        </Field>
        <fieldset className="chips">
          <legend>Moyens de paiement souhaités</legend>
          {PAYMENT_METHODS.map((m) => (
            <button
              type="button"
              key={m.code}
              className={methods.includes(m.code) ? "chip on" : "chip"}
              onClick={() => setMethods((ms) => (ms.includes(m.code) ? ms.filter((x) => x !== m.code) : [...ms, m.code]))}
            >
              {m.label}
            </button>
          ))}
        </fieldset>
        {status && <p className="small muted">{status}</p>}
        <button className="primary">Enregistrer</button>
      </form>
    </section>
  );
}
