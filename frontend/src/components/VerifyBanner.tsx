/** Bandeau « compte non vérifié » des parents et étudiants : la vérification de l'e-mail est facultative,
 * mais sans elle aucune notification (push, e-mail) n'est envoyée. */
import { FormEvent, useEffect, useState } from "react";

import { api, ApiError } from "../lib/api";
import { loadSession, saveSession } from "../lib/session";

export function VerifyBanner() {
  const session = loadSession();
  const concerned = session && (session.role === "parent" || session.role === "student");
  const [verified, setVerified] = useState<boolean>(session?.verified ?? true);
  const [open, setOpen] = useState(false);
  const [code, setCode] = useState("");
  const [msg, setMsg] = useState<string | null>(session?.notice ?? null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Source de vérité : le serveur (ex. vérifié depuis un autre appareil).
  useEffect(() => {
    if (!concerned) return;
    api<{ contact_verified: boolean }>("/auth/me").then((me) => {
      setVerified(me.contact_verified);
      const s = loadSession();
      if (s) saveSession({ ...s, verified: me.contact_verified, notice: undefined });
    }).catch(() => {});
  }, [concerned]);

  if (!concerned || verified) return null;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api("/auth/me/verify", "POST", { code });
      const s = loadSession();
      if (s) saveSession({ ...s, verified: true, notice: undefined });
      setVerified(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Code incorrect.");
    } finally {
      setBusy(false);
    }
  };

  const resend = async () => {
    setError(null);
    try {
      const r = await api<{ detail: string }>("/auth/me/resend-code", "POST", {});
      setMsg(r.detail);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Réessayez dans un instant.");
    }
  };

  return (
    <div className="verify-banner" role="status">
      <div className="verify-head">
        <span className="verify-icon" aria-hidden="true">!</span>
        <p><strong>Compte non vérifié.</strong> Entrez le code envoyé par e-mail pour recevoir les actualités et les notifications.</p>
        {!open && <button className="verify-cta" onClick={() => setOpen(true)}>Entrer le code</button>}
      </div>
      {open && (
        <form className="verify-form" onSubmit={submit}>
          <input inputMode="numeric" autoComplete="one-time-code" maxLength={6} placeholder="Code à 6 chiffres"
            value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} required />
          <button className="verify-cta" disabled={busy || code.length < 6}>Vérifier</button>
          <button type="button" className="link small" onClick={resend}>Renvoyer le code</button>
        </form>
      )}
      {msg && <p className="small verify-msg">{msg}</p>}
      {error && <p className="small verify-err">{error}</p>}
    </div>
  );
}
