import { loadSession, saveSession } from "./session";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

type Method = "GET" | "POST" | "PATCH" | "PUT";

export async function api<T>(path: string, method: Method = "GET", body?: unknown): Promise<T> {
  const session = loadSession();
  const headers: Record<string, string> = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (session) headers.Authorization = `Bearer ${session.token}`;

  let res: Response;
  try {
    res = await fetch(`/api/v1${path}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch {
    throw new ApiError(0, "Pas de connexion. Vérifiez le réseau et réessayez.");
  }

  if (res.status === 401 && session) {
    // Jeton expiré, PIN réinitialisé ou compte suspendu : retour à l'accueil.
    saveSession(null);
    window.location.assign("/commencer?expired=1");
    throw new ApiError(401, "Session expirée.");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = typeof data.detail === "string" ? data.detail : "Une erreur est survenue. Réessayez.";
    throw new ApiError(res.status, res.status === 429 ? "Trop d'essais. Patientez une minute." : detail);
  }
  return data as T;
}

/** Envoi de fichier (multipart). */
export async function upload<T>(path: string, form: FormData): Promise<T> {
  const session = loadSession();
  const headers: Record<string, string> = {};
  if (session) headers.Authorization = `Bearer ${session.token}`;
  let res: Response;
  try {
    res = await fetch(`/api/v1${path}`, { method: "POST", headers, body: form });
  } catch {
    throw new ApiError(0, "Pas de connexion. Vérifiez le réseau et réessayez.");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(res.status, typeof data.detail === "string" ? data.detail : "Envoi impossible.");
  return data as T;
}

export const formatXaf = (n: number) => `${n.toLocaleString("fr-FR")} FCFA`;

// --- Types partagés --------------------------------------------------------

export interface TokenOut {
  token: string;
  role: "parent" | "learner" | "tutor" | "student";
  display_name: string;
  contact_verified?: boolean;
  detail?: string;
}

export interface Option {
  id: number;
  name: string;
}

export interface LevelOpt extends Option {
  code: string;
  cycle: string;
  has_series: boolean;
}

export interface SeriesOpt extends Option {
  code: string;
  track: string;
}

export interface LearnerOut {
  id: number;
  first_name: string;
  last_name: string;
  matricule: string;
  sex: string;
  birth_year: number;
  subsystem: string;
  level: string;
  series: string | null;
  subjects: string[];
  tutoring_mode: string;
  tutors: string[];
}

export interface ParentOut {
  first_name: string;
  last_name: string;
  phone: string;
  email: string;
  city_id: number | null;
  neighborhood_id: number | null;
  address_details: string;
  preferred_payment_methods: string[];
  validation_status: string;
}

export interface ProfileRow {
  subject_id: number;
  subject: string;
  score_pct: number | null;
  source: "test" | "form" | null;
  confidence: "low" | "medium" | "high" | null;
  strengths: string[];
  to_reinforce: string[];
  recommendation: string;
  updated_at: string | null;
}

export interface LearnerDiagnostic {
  learner_id: number;
  first_name: string;
  latest_form: { created_at: string; objectives: string[]; sessions_per_week: number; days: string[]; slots: string[]; exam: string | null } | null;
  profile: ProfileRow[];
}

export interface Choice {
  code: string;
  label: string;
}
