import { FormEvent, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { ErrorNote, Shell } from "../../components/ui";
import { api, ApiError } from "../../lib/api";

interface Msg { id: number; author: string; from_admin: boolean; mine: boolean; body: string; created_at: string }
interface Group { id: number; name: string; kind: string; members: number; joined: boolean; unread: number }

function Conversation({ path, placeholder }: { path: string; placeholder: string }) {
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [body, setBody] = useState("");
  const [error, setError] = useState<string | null>(null);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let alive = true;
    const load = () => api<Msg[]>(path).then((m) => alive && setMsgs(m)).catch((e) => alive && setError(e.message));
    load();
    const id = window.setInterval(load, 15_000); // rafraîchissement simple, sans connexion permanente
    return () => { alive = false; window.clearInterval(id); };
  }, [path]);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [msgs.length]);

  const send = async (e: FormEvent) => {
    e.preventDefault();
    if (!body.trim()) return;
    try {
      setMsgs(await api<Msg[]>(path, "POST", { body }));
      setBody("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Envoi impossible.");
    }
  };

  return (
    <>
      <div className="chat">
        {msgs.length === 0 && <p className="muted">Aucun message pour l'instant.</p>}
        {msgs.map((m) => (
          <div key={m.id} className={`bubble ${m.mine ? "mine" : m.from_admin ? "admin" : ""}`}>
            {!m.mine && <span className="small author">{m.author}</span>}
            <span className="text">{m.body}</span>
            <span className="small time">{new Date(m.created_at).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" })}</span>
          </div>
        ))}
        <div ref={end} />
      </div>
      <ErrorNote message={error} />
      <form className="composer" onSubmit={send}>
        <textarea rows={2} value={body} onChange={(e) => setBody(e.target.value)} placeholder={placeholder} maxLength={2000} />
        <button className="primary">Envoyer</button>
      </form>
    </>
  );
}

export function TutorMessagesPage() {
  return (
    <Shell title="Administration">
      <Link to="/tuteur" className="small">← Retour</Link>
      <p className="muted small">Discussion privée avec l'équipe Teachers.</p>
      <Conversation path="/chat/direct" placeholder="Votre message à l'administration…" />
    </Shell>
  );
}

export function TutorGroupsPage() {
  const [groups, setGroups] = useState<Group[]>([]);
  useEffect(() => void api<Group[]>("/chat/groups").then(setGroups).catch(() => {}), []);
  const toggle = async (g: Group) => setGroups(await api<Group[]>(`/chat/groups/${g.id}/${g.joined ? "leave" : "join"}`, "POST"));
  return (
    <Shell title="Groupes de tuteurs">
      <Link to="/tuteur" className="small">← Retour</Link>
      <p className="muted small">Un groupe par matière et par quartier, animé par l'administration.</p>
      <ul className="list">
        {groups.map((g) => (
          <li key={g.id} className="card doc-row">
            <span>
              {g.joined ? <Link to={`/tuteur/groupes/${g.id}`}><strong>{g.name}</strong></Link> : <strong>{g.name}</strong>}
              <span className="small muted"> · {g.members} membre(s){g.unread ? ` · ${g.unread} non lu(s)` : ""}</span>
            </span>
            <button className={g.joined ? "link" : "secondary small-btn"} onClick={() => toggle(g)}>{g.joined ? "Quitter" : "Rejoindre"}</button>
          </li>
        ))}
      </ul>
    </Shell>
  );
}

export function GroupChatPage() {
  const { groupId } = useParams();
  return (
    <Shell title="Groupe">
      <Link to="/tuteur/groupes" className="small">← Groupes</Link>
      <Conversation path={`/chat/groups/${groupId}/messages`} placeholder="Message au groupe…" />
    </Shell>
  );
}
