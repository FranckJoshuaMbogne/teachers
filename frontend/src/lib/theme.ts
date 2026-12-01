/** Ambiance de l'espace élève : la couleur de la matière en cours (ou du jour) habille l'interface. */
import { useEffect, useState } from "react";

import { api } from "./api";

export interface Mood {
  state: "live" | "today" | "none";
  subject: string | null;
  color: string | null;
  color_ink: string | null;
  starts_at: string | null;
}

const KEYS = ["--accent", "--accent-ink", "--accent-soft", "--link", "--topbar", "--topbar-ink", "--mood", "--mood-ink",
  "--mood-paper", "--mood-on-ink"];

function luminance(hex: string): number {
  const n = parseInt(hex.replace("#", ""), 16);
  const ch = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((v) => {
    const c = v / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2];
}

function mix(hex: string, pct: number): string {
  const n = parseInt(hex.replace("#", ""), 16);
  const m = (v: number) => Math.round(v * pct + 255 * (1 - pct));
  return `rgb(${m((n >> 16) & 255)}, ${m((n >> 8) & 255)}, ${m(n & 255)})`;
}

export function applyMood(m: Mood | null) {
  const root = document.documentElement;
  const meta = document.querySelector('meta[name="theme-color"]');
  if (!m || !m.color || !m.color_ink) {
    KEYS.forEach((k) => root.style.removeProperty(k));
    root.classList.remove("mood-on");
    meta?.setAttribute("content", "#0E1726");
    return;
  }
  const light = luminance(m.color) > 0.6; // blanc, citron, jaune : on garde l'encre pour les actions et les liens
  const set = (k: string, v: string) => root.style.setProperty(k, v);
  set("--mood", m.color);
  set("--mood-ink", m.color_ink);
  set("--topbar", m.color);
  set("--topbar-ink", m.color_ink);
  set("--accent", light ? "#0E1726" : m.color);
  set("--accent-ink", light ? (luminance(m.color) > 0.95 ? "#ffffff" : m.color) : m.color_ink);
  set("--accent-soft", luminance(m.color) > 0.95 ? "#F1F2F4" : mix(m.color, 0.16));
  set("--link", light ? "#0E1726" : m.color);
  set("--mood-paper", luminance(m.color) > 0.95 ? "#F7F7F5" : mix(m.color, 0.07));
  set("--mood-on-ink", luminance(m.color) > 0.95 ? "#ffffff" : m.color);
  root.classList.add("mood-on");
  meta?.setAttribute("content", m.color);
}

export function useLearnerMood(enabled: boolean): Mood | null {
  const [mood, setMood] = useState<Mood | null>(null);
  useEffect(() => {
    if (!enabled) return;
    let alive = true;
    const load = () => api<Mood>("/learner/theme").then((m) => { if (alive) { setMood(m); applyMood(m); } }).catch(() => {});
    load();
    const t = setInterval(load, 60_000);
    const onVisible = () => document.visibilityState === "visible" && load();
    document.addEventListener("visibilitychange", onVisible);
    return () => { alive = false; clearInterval(t); document.removeEventListener("visibilitychange", onVisible); applyMood(null); };
  }, [enabled]);
  return mood;
}
