import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { Shell } from "../../components/ui";
import { api, formatXaf } from "../../lib/api";
import { loadSession } from "../../lib/session";

interface Offer {
  code: string;
  name: string;
  kind: string;
  kind_label: string;
  summary: string;
  cycles: string[];
  exam: string | null;
  session_minutes: number;
  sessions_per_week_options: number[];
  duration_weeks: number | null;
  prices: { cycle: string; sessions_per_week: number; monthly_price_xaf: number }[];
}

const CYCLES = [
  { code: "", label: "Tous" },
  { code: "primary", label: "Primaire" },
  { code: "lower_secondary", label: "Collège" },
  { code: "upper_secondary", label: "Lycée" },
];

export function CatalogPage() {
  const [cycle, setCycle] = useState("");
  const [offers, setOffers] = useState<Offer[]>([]);
  const loggedIn = !!loadSession();

  useEffect(() => {
    api<Offer[]>(`/catalog/offers${cycle ? `?cycle=${cycle}` : ""}`).then(setOffers).catch(() => {});
  }, [cycle]);

  const fromPrice = (o: Offer) => {
    const list = o.prices.filter((p) => !cycle || p.cycle === cycle).map((p) => p.monthly_price_xaf);
    return list.length ? `À partir de ${formatXaf(Math.min(...list))} / mois` : "Tarif sur devis après diagnostic";
  };

  return (
    <Shell title="Nos offres" onLogout={loggedIn}>
      <div className="segmented">
        {CYCLES.map((c) => (
          <button key={c.code} className={cycle === c.code ? "on" : ""} onClick={() => setCycle(c.code)}>
            {c.label}
          </button>
        ))}
      </div>
      <ul className="list" style={{ marginTop: "1rem" }}>
        {offers.map((o) => (
          <li key={o.code} className="card offer">
            <span className="tag">{o.kind_label}</span>
            <strong>{o.name}</strong>
            <p>{o.summary}</p>
            <p className="small muted">
              Séances de {o.session_minutes} min · {o.sessions_per_week_options.join(", ")} par semaine
              {o.duration_weeks ? ` · ${o.duration_weeks} semaines` : ""}
            </p>
            <p className="price">{fromPrice(o)}</p>
          </li>
        ))}
      </ul>
      {!loggedIn && (
        <Link to="/parent/inscription" className="primary block">
          Inscrire mon enfant
        </Link>
      )}
    </Shell>
  );
}
