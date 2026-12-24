import Link from "next/link";
import { currentLang, currentToken } from "@/lib/session";
import { marketing } from "@/lib/marketing";

export default async function Home() {
  const lang = await currentLang();
  const t = marketing[lang];
  const token = await currentToken();

  return (
    <div className="min-h-screen bg-navy-900">
      <header className="sticky top-0 z-20 border-b border-white/5 bg-navy-900/80 backdrop-blur">
        <div className="mx-auto flex w-full max-w-6xl items-center justify-between px-5 py-4">
          <Link href="/" className="flex items-center gap-2.5">
            <span className="h-2.5 w-2.5 rounded-full bg-cyan-400" />
            <span className="text-sm font-semibold tracking-wide text-white">DA.HEMA Intelligence</span>
          </Link>
          <nav className="hidden items-center gap-7 text-sm text-slate-400 md:flex">
            <a href="#platform" className="hover:text-white">{t.nav.platform}</a>
            <a href="#industries" className="hover:text-white">{t.nav.industries}</a>
            <a href="#how" className="hover:text-white">{t.nav.technology}</a>
            <a href="/docs" className="hover:text-white">{t.nav.docs}</a>
          </nav>
          <div className="flex items-center gap-3">
            <a
              href={`/api/lang?to=${lang === "ar" ? "en" : "ar"}&next=${encodeURIComponent("/")}`}
              className="text-sm text-slate-400 hover:text-white"
            >
              {lang === "ar" ? "English" : "العربية"}
            </a>
            <Link
              href={token ? "/dashboard" : "/login"}
              className="rounded-full bg-white px-4 py-2 text-sm font-medium text-navy-900 hover:bg-slate-200"
            >
              {t.nav.signIn}
            </Link>
          </div>
        </div>
      </header>

      {/* Hero */}
      <section className="relative overflow-hidden">
        <div
          aria-hidden
          className="pointer-events-none absolute inset-x-0 -top-40 h-[420px] bg-[radial-gradient(60%_60%_at_50%_0%,rgba(37,99,235,0.35),rgba(34,211,238,0.12),transparent_70%)]"
        />
        <div className="relative mx-auto w-full max-w-6xl px-5 pb-20 pt-20 sm:pt-28">
          <p className="text-xs uppercase tracking-[0.2em] text-cyan-400">{t.hero.eyebrow}</p>
          <h1 className="mt-6 max-w-3xl text-4xl font-semibold leading-[1.05] tracking-tight text-white sm:text-6xl">
            {t.hero.title}
          </h1>
          <p className="mt-6 max-w-2xl text-base leading-relaxed text-slate-400 sm:text-lg">{t.hero.body}</p>
          <div className="mt-9 flex flex-wrap items-center gap-3">
            <Link
              href={token ? "/dashboard" : "/login"}
              className="rounded-full bg-electric-500 px-6 py-3 text-sm font-medium text-white hover:bg-electric-400"
            >
              {t.hero.primary}
            </Link>
            <a
              href="#how"
              className="rounded-full border border-white/15 px-6 py-3 text-sm text-slate-200 hover:bg-white/5"
            >
              {t.hero.secondary}
            </a>
          </div>
          <p className="mt-6 text-xs text-slate-500">{t.hero.note}</p>
        </div>
      </section>

      {/* Problem */}
      <section id="how" className="border-t border-white/5 bg-navy-800/40">
        <div className="mx-auto w-full max-w-6xl px-5 py-20">
          <p className="text-xs uppercase tracking-[0.2em] text-cyan-400">{t.problem.eyebrow}</p>
          <h2 className="mt-5 max-w-3xl text-2xl font-semibold leading-snug text-white sm:text-3xl">
            {t.problem.title}
          </h2>
          <p className="mt-5 max-w-2xl text-sm leading-relaxed text-slate-400 sm:text-base">{t.problem.body}</p>
          <div className="mt-12 grid gap-5 md:grid-cols-3">
            {t.problem.points.map((point, index) => (
              <article key={point.title} className="rounded-2xl border border-white/10 bg-navy-900/60 p-6">
                <span className="text-xs font-mono text-cyan-400">0{index + 1}</span>
                <h3 className="mt-4 text-base font-medium text-white">{point.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-400">{point.body}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

      {/* Platform */}
      <section id="platform" className="border-t border-white/5">
        <div className="mx-auto w-full max-w-6xl px-5 py-20">
          <p className="text-xs uppercase tracking-[0.2em] text-cyan-400">{t.platform.eyebrow}</p>
          <h2 className="mt-5 max-w-3xl text-2xl font-semibold leading-snug text-white sm:text-3xl">
            {t.platform.title}
          </h2>
          <p className="mt-5 max-w-2xl text-sm leading-relaxed text-slate-400 sm:text-base">{t.platform.body}</p>
          <div className="mt-12 grid gap-5 sm:grid-cols-2">
            {t.platform.engines.map((engine) => (
              <article key={engine.name} className="rounded-2xl border border-white/10 bg-navy-800/50 p-7">
                <h3 className="text-lg font-medium text-white">{engine.name}</h3>
                <p className="mt-3 text-sm leading-relaxed text-slate-400">{engine.body}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

      {/* Industries */}
      <section id="industries" className="border-t border-white/5 bg-navy-800/40">
        <div className="mx-auto w-full max-w-6xl px-5 py-20">
          <p className="text-xs uppercase tracking-[0.2em] text-cyan-400">{t.industries.eyebrow}</p>
          <h2 className="mt-5 max-w-3xl text-2xl font-semibold leading-snug text-white sm:text-3xl">
            {t.industries.title}
          </h2>
          <p className="mt-5 max-w-2xl text-sm leading-relaxed text-slate-400 sm:text-base">{t.industries.body}</p>
          <div className="mt-10 grid grid-cols-2 gap-px overflow-hidden rounded-2xl border border-white/10 bg-white/10 sm:grid-cols-4">
            {t.industries.items.map((item) => (
              <div key={item} className="bg-navy-900 px-5 py-8 text-center text-sm text-slate-300">
                {item}
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Trust */}
      <section className="border-t border-white/5">
        <div className="mx-auto w-full max-w-6xl px-5 py-20">
          <p className="text-xs uppercase tracking-[0.2em] text-cyan-400">{t.trust.eyebrow}</p>
          <h2 className="mt-5 max-w-3xl text-2xl font-semibold leading-snug text-white sm:text-3xl">
            {t.trust.title}
          </h2>
          <p className="mt-5 max-w-2xl text-sm leading-relaxed text-slate-400 sm:text-base">{t.trust.body}</p>
          <div className="mt-12 grid gap-5 md:grid-cols-3">
            {t.trust.points.map((point) => (
              <article key={point.title} className="rounded-2xl border border-white/10 bg-navy-800/50 p-6">
                <h3 className="text-base font-medium text-white">{point.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-400">{point.body}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

      {/* CTA */}
      <section className="border-t border-white/5">
        <div className="mx-auto w-full max-w-6xl px-5 py-20">
          <div className="rounded-3xl border border-electric-500/30 bg-[radial-gradient(120%_120%_at_0%_0%,rgba(37,99,235,0.25),transparent_60%)] p-10 sm:p-14">
            <h2 className="max-w-2xl text-2xl font-semibold text-white sm:text-3xl">{t.cta.title}</h2>
            <p className="mt-4 max-w-2xl text-sm leading-relaxed text-slate-300 sm:text-base">{t.cta.body}</p>
            <Link
              href={token ? "/dashboard" : "/login"}
              className="mt-8 inline-block rounded-full bg-white px-6 py-3 text-sm font-medium text-navy-900 hover:bg-slate-200"
            >
              {t.cta.action}
            </Link>
          </div>
        </div>
      </section>

      <footer className="border-t border-white/5">
        <div className="mx-auto flex w-full max-w-6xl flex-col gap-3 px-5 py-10 text-sm text-slate-500 sm:flex-row sm:items-center sm:justify-between">
          <p>© 2026 DA.HEMA Intelligence. {t.footer.note}</p>
          <a href="/docs" className="hover:text-slate-300">{t.footer.docs}</a>
        </div>
      </footer>
    </div>
  );
}
