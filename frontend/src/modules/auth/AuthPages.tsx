import { InstallSection } from "../install/InstallSection";
import { FormEvent, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";

import { ErrorNote, Field, Shell } from "../../components/ui";
import { api, ApiError, TokenOut } from "../../lib/api";
import { saveSession } from "../../lib/session";

export const HOME_BY_ROLE = { parent: "/parent", learner: "/eleve", tutor: "/tuteur", student: "/etudiant" } as const;

function useLogin() {
  const navigate = useNavigate();
  return (t: TokenOut) => {
    saveSession({ token: t.token, role: t.role, displayName: t.display_name });
    navigate(HOME_BY_ROLE[t.role], { replace: true });
  };
}

function useSubmit() {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const run = async (fn: () => Promise<void>) => {
    setError(null);
    setBusy(true);
    try {
      await fn();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Une erreur est survenue.");
    } finally {
      setBusy(false);
    }
  };
  return { error, busy, run };
}

export function HomePage() {
  const expired = new URLSearchParams(useLocation().search).has("expired");
  return (
    <Shell title="Bienvenue sur Teachers" onLogout={false}>
      <p className="lead">Cours à domicile de la SIL à la Terminale, suivis séance par séance.</p>
      <a href="#telecharger" className="primary install-cta inline-cta">⬇ Télécharger l'appli</a>
      {expired && <p className="notice">Votre session a expiré ou votre accès a changé. Reconnectez-vous.</p>}
      <div className="role-grid">
        <Link className="role-card" to="/parent/connexion">
          <strong>Je suis parent</strong>
          <span>Inscrire mes enfants et suivre leurs cours</span>
        </Link>
        <Link className="role-card" to="/eleve/connexion">
          <strong>Je suis élève</strong>
          <span>Mon matricule et mon PIN</span>
        </Link>
        <Link className="role-card" to="/tuteur/connexion">
          <strong>Je suis tuteur</strong>
          <span>Mon téléphone et mon PIN</span>
        </Link>
        <Link className="role-card" to="/etudiant/connexion">
          <strong>Je suis étudiant</strong>
          <span>Concours, soutien universitaire, mémoire</span>
        </Link>
      </div>
      <div className="home-links">
        <Link to="/offres">Voir nos offres</Link>
        <Link to="/devenir-tuteur">Devenir tuteur</Link>
      </div>
      <InstallSection />
    </Shell>
  );
}

export function ParentLoginPage({ who = "parent" }: { who?: "parent" | "student" }) {
  const login = useLogin();
  const { error, busy, run } = useSubmit();
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");

  const submit = (e: FormEvent) => {
    e.preventDefault();
    run(async () => login(await api<TokenOut>(`/auth/${who}/login`, "POST", { phone, password })));
  };

  return (
    <Shell title={who === "student" ? "Connexion étudiant" : "Connexion parent"} onLogout={false}>
      <form onSubmit={submit} className="card form">
        <Field label="Téléphone">
          <input inputMode="tel" autoComplete="tel" placeholder="6XX XX XX XX" value={phone} onChange={(e) => setPhone(e.target.value)} required />
        </Field>
        <Field label="Mot de passe">
          <input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        </Field>
        <ErrorNote message={error} />
        <button className="primary" disabled={busy}>Se connecter</button>
        <p className="muted">
          Pas encore de compte ? <Link to={who === "student" ? "/etudiant/inscription" : "/parent/inscription"}>{who === "student" ? "Créer un compte étudiant" : "Créer un compte parent"}</Link>
        </p>
      </form>
    </Shell>
  );
}

export function ParentRegisterPage({ who = "parent" }: { who?: "parent" | "student" }) {
  const login = useLogin();
  const { error, busy, run } = useSubmit();
  const [step, setStep] = useState<"form" | "otp">("form");
  const [form, setForm] = useState({ first_name: "", last_name: "", phone: "", email: "", password: "" });
  const [code, setCode] = useState("");
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value });

  const register = (e: FormEvent) => {
    e.preventDefault();
    run(async () => {
      await api(`/auth/${who}/register`, "POST", form);
      setStep("otp");
    });
  };
  const verify = (e: FormEvent) => {
    e.preventDefault();
    run(async () => login(await api<TokenOut>(`/auth/${who}/verify-otp`, "POST", { phone: form.phone, code })));
  };

  return (
    <Shell title={who === "student" ? "Créer un compte étudiant" : "Créer un compte parent"} onLogout={false}>
      {step === "form" ? (
        <form onSubmit={register} className="card form">
          <div className="row">
            <Field label="Prénom"><input value={form.first_name} onChange={set("first_name")} required /></Field>
            <Field label="Nom"><input value={form.last_name} onChange={set("last_name")} required /></Field>
          </div>
          <Field label="Téléphone">
            <input inputMode="tel" placeholder="6XX XX XX XX" value={form.phone} onChange={set("phone")} required />
          </Field>
          <Field label="E-mail" hint="Un code de vérification vous sera envoyé à cette adresse.">
            <input type="email" autoComplete="email" value={form.email} onChange={set("email")} required />
          </Field>
          <Field label="Mot de passe" hint="8 caractères minimum.">
            <input type="password" autoComplete="new-password" value={form.password} onChange={set("password")} required minLength={8} />
          </Field>
          <ErrorNote message={error} />
          <button className="primary" disabled={busy}>Créer mon compte</button>
        </form>
      ) : (
        <form onSubmit={verify} className="card form">
          <p>Saisissez le code à 6 chiffres envoyé à {form.email}. Pensez à regarder dans les courriers indésirables.</p>
          <Field label="Code reçu par e-mail">
            <input inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} onChange={(e) => setCode(e.target.value)} required />
          </Field>
          <ErrorNote message={error} />
          <button className="primary" disabled={busy}>Vérifier</button>
          <button
            type="button"
            className="link"
            onClick={() => run(async () => void (await api(`/auth/${who}/otp/resend`, "POST", { phone: form.phone })))}
          >
            Renvoyer le code
          </button>
        </form>
      )}
    </Shell>
  );
}

export function PinLoginPage({ who }: { who: "learner" | "tutor" }) {
  const login = useLogin();
  const { error, busy, run } = useSubmit();
  const [identifier, setIdentifier] = useState("");
  const [pin, setPin] = useState("");
  const learner = who === "learner";

  const submit = (e: FormEvent) => {
    e.preventDefault();
    run(async () => login(await api<TokenOut>(`/auth/${who}/login`, "POST", { identifier, pin })));
  };

  return (
    <Shell title={learner ? "Connexion élève" : "Connexion tuteur"} onLogout={false}>
      <form onSubmit={submit} className="card form">
        <Field label={learner ? "Matricule" : "Téléphone"} hint={learner ? "Exemple : TCH-7K4P9X" : undefined}>
          <input
            value={identifier}
            onChange={(e) => setIdentifier(e.target.value)}
            inputMode={learner ? "text" : "tel"}
            autoCapitalize={learner ? "characters" : "off"}
            required
          />
        </Field>
        <Field label="PIN (4 chiffres)">
          <input
            className="pin-input"
            type="password"
            inputMode="numeric"
            pattern="\d{4}"
            maxLength={4}
            value={pin}
            onChange={(e) => setPin(e.target.value.replace(/\D/g, ""))}
            required
          />
        </Field>
        <ErrorNote message={error} />
        <button className="primary" disabled={busy}>Se connecter</button>
        <p className="muted small">
          {learner ? "PIN oublié ? Demande à ton tuteur de le réinitialiser." : "PIN oublié ? L'administration le réinitialise pour vous."}
        </p>
      </form>
    </Shell>
  );
}
