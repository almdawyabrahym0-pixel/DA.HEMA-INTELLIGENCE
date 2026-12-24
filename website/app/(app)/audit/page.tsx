import { API_URL, currentLang, currentToken } from "@/lib/session";
import { getDictionary } from "@/lib/i18n";

type Entry = {
  id: string;
  action: string;
  entity_type: string;
  entity_id: string | null;
  created_at: string | null;
};

export default async function AuditPage() {
  const t = getDictionary(await currentLang());
  const token = await currentToken();
  let entries: Entry[] = [];
  let forbidden = false;
  let unreachable = false;

  if (token) {
    try {
      const response = await fetch(`${API_URL}/api/v1/audit?limit=50`, {
        headers: { Authorization: `Bearer ${token}` },
        cache: "no-store",
      });
      if (response.status === 403) {
        forbidden = true;
      } else if (response.ok) {
        const payload = await response.json();
        entries = payload.entries ?? [];
      } else {
        unreachable = true;
      }
    } catch {
      unreachable = true;
    }
  }

  return (
    <section className="flex flex-col gap-6">
      <header>
        <h1 className="text-xl font-semibold text-white">{t.auditTitle}</h1>
        <p className="mt-1 text-sm text-slate-400">{t.auditIntro}</p>
      </header>

      {forbidden ? (
        <div className="card border-amber-500/30 text-sm text-amber-300">{t.notAllowed}</div>
      ) : unreachable ? (
        <div className="card text-sm text-red-300">{t.apiDown}</div>
      ) : entries.length === 0 ? (
        <div className="card text-sm text-slate-400">{t.auditEmpty}</div>
      ) : (
        <ul className="card divide-y divide-white/5 p-0">
          {entries.map((entry) => (
            <li key={entry.id} className="flex flex-wrap items-center justify-between gap-2 px-6 py-3">
              <div className="flex items-center gap-3">
                <span className="rounded-md bg-white/5 px-2 py-0.5 font-mono text-xs text-cyan-400">
                  {entry.action}
                </span>
                <span className="text-sm text-slate-300">
                  {entry.entity_type}
                  {entry.entity_id ? ` · ${entry.entity_id.slice(0, 8)}` : ""}
                </span>
              </div>
              <span className="text-xs text-slate-500" dir="ltr">
                {entry.created_at ?? ""}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
