import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { Shell } from "../../components/ui";
import { api, ApiError } from "../../lib/api";

interface Item {
  id: number;
  title: string;
  body: string;
  url: string;
  created_at: string;
  read: boolean;
}

export interface Inbox {
  unread: number;
  items: Item[];
}

interface Prefs {
  push_enabled: boolean;
  email_enabled: boolean;
  reminders_enabled: boolean;
}

function urlB64ToUint8Array(base64: string) {
  const padding = "=".repeat((4 - (base64.length % 4)) % 4);
  const raw = atob((base64 + padding).replace(/-/g, "+").replace(/_/g, "/"));
  return Uint8Array.from([...raw].map((c) => c.charCodeAt(0)));
}

export function pushSupported() {
  return "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
}

/** Abonne cet appareil aux notifications push. Renvoie un message à afficher. */
export async function enablePush(): Promise<string> {
  if (!pushSupported()) {
    return "Ce navigateur ne gère pas les notifications. Sur iPhone, installez d'abord Teachers sur l'écran d'accueil (iOS 16.4+).";
  }
  const permission = await Notification.requestPermission();
  if (permission !== "granted") return "Notifications refusées. Vous pouvez les autoriser dans les réglages du navigateur.";
  const { public_key } = await api<{ public_key: string }>("/notifications/vapid-key");
  if (!public_key) return "Les notifications push ne sont pas encore configurées sur le serveur.";
  const reg = await navigator.serviceWorker.ready;
  const sub =
    (await reg.pushManager.getSubscription()) ??
    (await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: urlB64ToUint8Array(public_key) }));
  const json = sub.toJSON();
  await api("/notifications/push-subscriptions", "POST", {
    endpoint: json.endpoint,
    p256dh: json.keys?.p256dh,
    auth: json.keys?.auth,
    user_agent: navigator.userAgent.slice(0, 200),
  });
  return "Notifications activées sur cet appareil.";
}

/** Cloche de la barre du haut : nombre de notifications non lues, rafraîchi toutes les minutes. */
export function Bell() {
  const [unread, setUnread] = useState(0);
  useEffect(() => {
    let alive = true;
    const load = () => api<Inbox>("/notifications?limit=1").then((r) => alive && setUnread(r.unread)).catch(() => {});
    load();
    const id = window.setInterval(load, 60_000);
    return () => {
      alive = false;
      window.clearInterval(id);
    };
  }, []);
  return (
    <Link to="/notifications" className="bell" aria-label={`Notifications${unread ? ` (${unread} non lues)` : ""}`}>
      <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden>
        <path fill="currentColor" d="M12 22a2.5 2.5 0 0 0 2.45-2h-4.9A2.5 2.5 0 0 0 12 22Zm7-6V11a7 7 0 0 0-5-6.7V3.5a2 2 0 0 0-4 0v.8A7 7 0 0 0 5 11v5l-2 2v1h18v-1l-2-2Z" />
      </svg>
      {unread > 0 && <span className="bell-count">{unread > 9 ? "9+" : unread}</span>}
    </Link>
  );
}

export function NotificationsPage() {
  const navigate = useNavigate();
  const [inbox, setInbox] = useState<Inbox | null>(null);
  const [prefs, setPrefs] = useState<Prefs | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    api<Inbox>("/notifications").then(setInbox).catch(() => {});
    api<Prefs>("/notifications/preferences").then(setPrefs).catch(() => {});
  }, []);

  const open = async (n: Item) => {
    if (!n.read) setInbox(await api<Inbox>(`/notifications/${n.id}/read`, "POST"));
    if (n.url) navigate(n.url);
  };
  const savePrefs = async (next: Prefs) => {
    setPrefs(next);
    await api("/notifications/preferences", "PUT", next).catch(() => {});
  };
  const activate = async () => {
    try {
      setMessage(await enablePush());
    } catch (e) {
      setMessage(e instanceof ApiError ? e.message : "Activation impossible sur cet appareil.");
    }
  };

  return (
    <Shell title="Notifications">
      <div className="card form">
        <button className="primary" onClick={activate}>Activer les notifications sur ce téléphone</button>
        {message && <p className="small">{message}</p>}
        {prefs && (
          <>
            <label className="check"><input type="checkbox" checked={prefs.push_enabled} onChange={(e) => savePrefs({ ...prefs, push_enabled: e.target.checked })} /> Notifications sur le téléphone</label>
            <label className="check"><input type="checkbox" checked={prefs.email_enabled} onChange={(e) => savePrefs({ ...prefs, email_enabled: e.target.checked })} /> E-mails</label>
            <label className="check"><input type="checkbox" checked={prefs.reminders_enabled} onChange={(e) => savePrefs({ ...prefs, reminders_enabled: e.target.checked })} /> Rappels avant les cours (24 h et 1 h)</label>
            <p className="small muted">Les alertes importantes (tuteur affecté, séance annulée, accès suspendu) sont toujours envoyées.</p>
          </>
        )}
      </div>

      <div className="section-head">
        <h2>Reçues</h2>
        {inbox && inbox.unread > 0 && (
          <button className="link" onClick={async () => setInbox(await api<Inbox>("/notifications/read-all", "POST"))}>Tout marquer comme lu</button>
        )}
      </div>
      {inbox?.items.length === 0 && <p className="muted">Aucune notification pour l'instant.</p>}
      <ul className="list">
        {inbox?.items.map((n) => (
          <li key={n.id}>
            <button className={n.read ? "card notif" : "card notif unread"} onClick={() => open(n)}>
              <strong>{n.title}</strong>
              <span>{n.body}</span>
              <span className="small muted">{new Date(n.created_at).toLocaleString("fr-FR", { dateStyle: "medium", timeStyle: "short" })}</span>
            </button>
          </li>
        ))}
      </ul>
    </Shell>
  );
}
