import { currentLang } from "@/lib/session";
import { getDictionary } from "@/lib/i18n";

export default async function DashboardPage() {
  const t = getDictionary(await currentLang());
  const cards = [t.revenue, t.margin, t.stockouts, t.openDecisions];

  return (
    <section className="flex flex-col gap-6">
      <header>
        <h1 className="text-xl font-semibold text-white">{t.dashboardTitle}</h1>
        <p className="mt-1 text-sm text-slate-400">{t.dashboardIntro}</p>
      </header>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {cards.map((label) => (
          <div key={label} className="card">
            <p className="text-sm text-slate-400">{label}</p>
            <p className="mt-3 text-2xl font-semibold text-slate-500">{t.noData}</p>
            <p className="mt-1 text-xs text-slate-600">—</p>
          </div>
        ))}
      </div>

      <div className="card flex flex-col gap-2">
        <h2 className="text-base font-medium text-slate-200">{t.emptyTitle}</h2>
        <p className="text-sm text-slate-400">{t.emptyBody}</p>
      </div>
    </section>
  );
}
