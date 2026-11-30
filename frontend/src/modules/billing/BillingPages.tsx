import { FormEvent, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { ErrorNote, Field, Shell } from "../../components/ui";
import { api, ApiError, formatXaf, upload } from "../../lib/api";
import { loadSession } from "../../lib/session";

interface Method { id: number; kind: string; label: string; account_number: string; beneficiary_name: string; steps: string[] }
interface Proof { id: number; method: string; amount_declared: number; status: string; status_label: string; rejection_reason: string; created_at: string }
interface Invoice {
  id: number; number: string; period_label: string; status: string; base_amount: number; penalty: number; total_due: number;
  amount_paid: number; remaining: number; due_date: string; effective_due: string; extension_days: number; overdue: boolean;
  can_extend: boolean; extension_options: number[]; has_receipt: boolean; lines: { label: string; amount: number }[]; proofs: Proof[];
}

const dmy = (iso: string) => new Date(iso).toLocaleDateString("fr-FR", { day: "numeric", month: "long" });

async function openReceipt(inv: Invoice) {
  const token = loadSession()?.token;
  const res = await fetch(`/api/v1/billing/invoices/${inv.id}/receipt`, { headers: { Authorization: `Bearer ${token}` } });
  if (!res.ok) return;
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = `${inv.number}.pdf`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

export function PaymentsPage() {
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [methods, setMethods] = useState<Method[]>([]);
  const [paying, setPaying] = useState<Invoice | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const load = () => api<Invoice[]>("/billing/invoices").then(setInvoices).catch(() => {});
  useEffect(() => {
    load();
    api<Method[]>("/billing/methods").then(setMethods).catch(() => {});
  }, []);

  const extend = async (inv: Invoice, days: number) => {
    try {
      await api(`/billing/invoices/${inv.id}/extension`, "POST", { days });
      setMsg(`Dérogation accordée : nouvelle date limite dans ${days} jours.`);
      load();
    } catch (e) {
      setMsg(e instanceof ApiError ? e.message : "Erreur.");
    }
  };

  const open = invoices.filter((i) => i.status === "open");
  const paid = invoices.filter((i) => i.status === "paid");
  return (
    <Shell title="Paiements">
      <Link to="/parent" className="small">← Retour</Link>
      <p className="muted">Le mois se paie au plus tard le 5 du mois suivant. Rappels le 25, le dernier jour du mois et le 5.</p>
      {msg && <p className="notice">{msg}</p>}
      {open.length === 0 && <div className="card placeholder">Rien à payer pour l'instant.</div>}
      {open.map((inv) => (
        <div key={inv.id} className={`card invoice ${inv.overdue ? "late" : ""}`}>
          <div className="section-head">
            <strong>{inv.period_label}</strong>
            <span className={`badge ${inv.overdue ? "ko" : "wait"}`}>{inv.overdue ? "En retard" : "À payer"}</span>
          </div>
          <p className="amount">{formatXaf(inv.remaining)}</p>
          <p className="small muted">
            Date limite : {dmy(inv.effective_due)}{inv.extension_days ? ` (dérogation de ${inv.extension_days} jours)` : ""}
          </p>
          <ul className="lines">
            {inv.lines.map((l) => <li key={l.label}><span>{l.label}</span><span>{formatXaf(l.amount)}</span></li>)}
            {inv.penalty > 0 && <li className="error"><span>Amende de retard (25 %)</span><span>{formatXaf(inv.penalty)}</span></li>}
            {inv.amount_paid > 0 && <li><span>Déjà reçu</span><span>− {formatXaf(inv.amount_paid)}</span></li>}
          </ul>
          {inv.proofs.map((p) => (
            <p key={p.id} className="small">
              Preuve du {dmy(p.created_at)} ({formatXaf(p.amount_declared)}, {p.method}) : <strong>{p.status_label}</strong>
              {p.rejection_reason && ` — ${p.rejection_reason}`}
            </p>
          ))}
          <button className="primary block" onClick={() => setPaying(inv)}>Payer</button>
          {inv.can_extend && (
            <div className="extend">
              <span className="small">Pas les moyens avant le 5 ? Demandez une dérogation :</span>
              <div className="chips">
                {inv.extension_options.map((d) => <button key={d} className="chip" onClick={() => extend(inv, d)}>+{d} jours</button>)}
              </div>
            </div>
          )}
        </div>
      ))}
      {paid.length > 0 && (
        <>
          <h2>Historique</h2>
          <ul className="list">
            {paid.map((inv) => (
              <li key={inv.id} className="card doc-row">
                <span><strong>{inv.period_label}</strong><span className="small muted"> · {formatXaf(inv.amount_paid)}</span></span>
                {inv.has_receipt && <button className="link" onClick={() => openReceipt(inv)}>Reçu PDF</button>}
              </li>
            ))}
          </ul>
        </>
      )}
      {paying && <PayDialog invoice={paying} methods={methods} onClose={() => setPaying(null)} onDone={() => { setPaying(null); setMsg("Preuve envoyée : Teachers la vérifie, vous recevrez le reçu dès la validation."); load(); }} />}
    </Shell>
  );
}

function PayDialog({ invoice, methods, onClose, onDone }: { invoice: Invoice; methods: Method[]; onClose: () => void; onDone: () => void }) {
  const [methodId, setMethodId] = useState(methods[0]?.id ?? 0);
  const [amount, setAmount] = useState(String(invoice.remaining));
  const [ref, setRef] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const m = methods.find((x) => x.id === methodId);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setError(null);
    const fd = new FormData();
    fd.append("method_id", String(methodId));
    fd.append("amount", amount.replace(/\s/g, ""));
    fd.append("transaction_ref", ref);
    fd.append("file", file);
    try {
      await upload(`/billing/invoices/${invoice.id}/proofs`, fd);
      onDone();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Envoi impossible.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="overlay" role="dialog" aria-modal="true" onClick={onClose}>
      <form className="sheet pay" onSubmit={submit} onClick={(e) => e.stopPropagation()}>
        <h2>Payer {invoice.period_label}</h2>
        <p className="amount">{formatXaf(invoice.remaining)}</p>
        {methods.length === 0 ? <p className="error">Aucun moyen de paiement configuré. Contactez le service Teachers.</p> : (
          <>
            <div className="segmented">
              {methods.map((x) => <button type="button" key={x.id} className={x.id === methodId ? "on" : ""} onClick={() => setMethodId(x.id)}>{x.label}</button>)}
            </div>
            {m && (
              <div className="card beneficiary">
                <span className="small muted">Envoyer à</span>
                <strong className="number">{m.account_number}</strong>
                <span>Bénéficiaire : <strong>{m.beneficiary_name}</strong></span>
                <ol className="steps">{m.steps.map((s) => <li key={s}>{s}</li>)}</ol>
                <span className="small muted">Vérifiez le nom du bénéficiaire avant de valider le transfert.</span>
              </div>
            )}
            <h3>Après le transfert</h3>
            <Field label="Montant envoyé (FCFA)"><input inputMode="numeric" value={amount} onChange={(e) => setAmount(e.target.value)} required /></Field>
            <Field label="ID de transaction (facultatif)" hint="Affiché dans le SMS de confirmation."><input value={ref} onChange={(e) => setRef(e.target.value)} /></Field>
            <Field label="Capture d'écran du paiement"><input type="file" accept="image/*,.pdf" onChange={(e) => setFile(e.target.files?.[0] ?? null)} required /></Field>
            <ErrorNote message={error} />
            <button className="primary" disabled={busy || !file}>Envoyer la preuve</button>
          </>
        )}
        <button type="button" className="secondary" onClick={onClose}>Fermer</button>
      </form>
    </div>
  );
}

interface Balance { balance: number; credits: { date: string; amount: number; memo: string }[]; payouts: { date: string; amount: number; method: string }[] }

export function TutorBalancePage() {
  const [b, setB] = useState<Balance | null>(null);
  useEffect(() => void api<Balance>("/billing/tutor/balance").then(setB).catch(() => {}), []);
  return (
    <Shell title="Mon solde">
      <Link to="/tuteur" className="small">← Retour</Link>
      {b && (
        <>
          <div className="card result"><span className="big-score">{formatXaf(b.balance)}</span><span className="small muted">à recevoir de Teachers</span></div>
          <h2>Crédits</h2>
          {b.credits.length === 0 && <p className="muted">Les crédits apparaissent quand Teachers valide le paiement d'une famille.</p>}
          <ul className="list">{b.credits.map((c, i) => <li key={i} className="card doc-row"><span>{c.memo}<br /><span className="small muted">{dmy(c.date)}</span></span><strong>+{formatXaf(c.amount)}</strong></li>)}</ul>
          {b.payouts.length > 0 && (
            <>
              <h2>Versements reçus</h2>
              <ul className="list">{b.payouts.map((p, i) => <li key={i} className="card doc-row"><span>{p.method}<br /><span className="small muted">{dmy(p.date)}</span></span><strong>{formatXaf(p.amount)}</strong></li>)}</ul>
            </>
          )}
        </>
      )}
    </Shell>
  );
}

export function OverdueFamilies() {
  const [rows, setRows] = useState<{ family: string; learners: string[]; period: string; days_late: number }[]>([]);
  useEffect(() => void api<typeof rows>("/billing/tutor/overdue-families").then(setRows).catch(() => {}), []);
  if (!rows.length) return null;
  return (
    <div className="card overdue">
      <strong>Paiements en attente</strong>
      <p className="small muted">Rappelez-le poliment lors de votre prochaine séance à domicile.</p>
      <ul className="lines">{rows.map((r) => <li key={r.family + r.period}><span>Famille {r.family} ({r.learners.join(", ")}) · {r.period}</span><span>{r.days_late} j</span></li>)}</ul>
    </div>
  );
}
