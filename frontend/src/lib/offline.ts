/**
 * File d'attente hors ligne pour le démarrage et la fin des séances.
 * Sans réseau, l'action est gardée avec l'heure du téléphone puis envoyée au retour
 * du réseau ; le serveur la marque « validation différée ».
 */
import { api, ApiError } from "./api";

const KEY = "teachers.offlineQueue";

interface Pending {
  path: string;
  body: Record<string, unknown>;
  label: string;
}

function read(): Pending[] {
  try {
    return JSON.parse(localStorage.getItem(KEY) || "[]");
  } catch {
    return [];
  }
}

function write(items: Pending[]) {
  try {
    localStorage.setItem(KEY, JSON.stringify(items));
  } catch {
    /* stockage indisponible */
  }
}

export function pendingCount() {
  return read().length;
}

/** Envoie l'action ; sans réseau, la met en file avec l'heure du téléphone. Renvoie "sent" ou "queued". */
export async function sendOrQueue(path: string, body: Record<string, unknown>, label: string): Promise<"sent" | "queued"> {
  try {
    await api(path, "POST", body);
    return "sent";
  } catch (e) {
    if (e instanceof ApiError && e.status === 0) {
      write([...read(), { path, label, body: { ...body, offline: true, device_time: new Date().toISOString() } }]);
      return "queued";
    }
    throw e;
  }
}

export async function flushQueue(): Promise<string[]> {
  const done: string[] = [];
  const rest: Pending[] = [];
  for (const item of read()) {
    try {
      await api(item.path, "POST", item.body);
      done.push(item.label);
    } catch (e) {
      if (e instanceof ApiError && e.status === 0) rest.push(item);
      // une erreur métier (code faux, séance déjà démarrée) est abandonnée : le serveur fait foi
    }
  }
  write(rest);
  return done;
}

if (typeof window !== "undefined") {
  window.addEventListener("online", () => void flushQueue());
}
