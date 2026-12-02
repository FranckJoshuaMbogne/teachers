/** Bandeau visible partout quand l'administrateur a activé le mode démo. */
import { useEffect, useState } from "react";

import { api } from "../lib/api";

let cached: boolean | null = null;

export function DemoRibbon() {
  const [on, setOn] = useState<boolean>(cached ?? false);
  useEffect(() => {
    if (cached !== null) return;
    api<{ demo_mode: boolean }>("/core/service").then((s) => { cached = s.demo_mode; setOn(s.demo_mode); }).catch(() => {});
  }, []);
  if (!on) return null;
  return <div className="demo-ribbon" role="note">MODE DÉMO · données fictives</div>;
}
