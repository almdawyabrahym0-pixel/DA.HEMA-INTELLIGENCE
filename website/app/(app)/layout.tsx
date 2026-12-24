import { redirect } from "next/navigation";
import Nav from "@/components/Nav";
import LogoutButton from "@/components/LogoutButton";
import LanguageToggle from "@/components/LanguageToggle";
import { currentLang, currentPrincipal } from "@/lib/session";
import { getDictionary } from "@/lib/i18n";

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const principal = await currentPrincipal();
  if (!principal) redirect("/login");

  const lang = await currentLang();
  const t = getDictionary(lang);
  const items = [
    { href: "/dashboard", label: t.nav.dashboard },
    { href: "/analytics", label: t.nav.analytics },
    { href: "/forecasts", label: t.nav.forecasts },
    { href: "/decisions", label: t.nav.decisions },
    { href: "/audit", label: t.nav.audit },
  ];

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-10 border-b border-white/10 bg-navy-900/85 backdrop-blur">
        <div className="flex items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <span className="h-2.5 w-2.5 rounded-full bg-cyan-400" />
            <span className="text-sm font-medium text-white">{t.product}</span>
          </div>
          <div className="flex items-center gap-2 text-sm text-slate-400 sm:gap-3">
            <span className="hidden sm:inline" dir="ltr">
              {principal.email}
            </span>
            <span className="rounded-full bg-white/5 px-2 py-0.5 text-xs">
              {t.role}: {principal.role}
            </span>
            <LanguageToggle label={t.switchLanguage} current={lang} />
            <LogoutButton label={t.signOut} />
          </div>
        </div>
        <div className="flex gap-1 overflow-x-auto px-3 pb-2 md:hidden">
          {items.map((item) => (
            <a
              key={item.href}
              href={item.href}
              className="whitespace-nowrap rounded-lg px-3 py-1.5 text-sm text-slate-300 hover:bg-white/5"
            >
              {item.label}
            </a>
          ))}
        </div>
      </header>

      <div className="mx-auto flex w-full max-w-7xl">
        <aside className="sticky top-[57px] hidden h-[calc(100vh-57px)] w-64 shrink-0 border-e border-white/10 p-4 md:block">
          <Nav items={items} />
          <p className="mt-8 px-4 text-xs leading-relaxed text-slate-500">{t.tagline}</p>
        </aside>
        <main className="min-w-0 flex-1 p-4 sm:p-6 lg:p-8">{children}</main>
      </div>
    </div>
  );
}
