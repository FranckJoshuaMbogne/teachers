export type Role = "parent" | "learner" | "tutor" | "student";

export interface Session {
  token: string;
  role: Role;
  displayName: string;
  /** Parents et étudiants : e-mail vérifié (sinon bandeau + pas de notifications envoyées). */
  verified?: boolean;
  /** Message à afficher une fois après l'inscription (ex. e-mail non parti). */
  notice?: string;
}

const KEY = "teachers.session";

export function loadSession(): Session | null {
  try {
    const raw = localStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as Session) : null;
  } catch {
    return null;
  }
}

export function saveSession(s: Session | null): void {
  try {
    if (s) localStorage.setItem(KEY, JSON.stringify(s));
    else localStorage.removeItem(KEY);
  } catch {
    /* stockage indisponible : la session reste en mémoire */
  }
}
