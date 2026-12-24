import { redirect } from "next/navigation";
import LoginForm from "@/components/LoginForm";
import { currentLang, currentToken } from "@/lib/session";
import { getDictionary } from "@/lib/i18n";

export default async function LoginPage() {
  if (await currentToken()) redirect("/dashboard");
  const lang = await currentLang();
  const t = getDictionary(lang);

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-md flex-col justify-center px-6 py-12">
      <div className="flex items-center gap-3">
        <span className="h-2.5 w-2.5 rounded-full bg-cyan-400" />
        <h1 className="text-lg font-semibold text-white">{t.product}</h1>
      </div>
      <p className="mt-2 text-sm text-slate-400">{t.tagline}</p>

      <div className="card mt-8">
        <h2 className="text-base font-medium text-white">{t.signIn}</h2>
        <p className="mt-1 text-xs text-slate-500">{t.loginHint}</p>
        <LoginForm
          email={t.email}
          password={t.password}
          submit={t.signIn}
          busy={t.signingIn}
          failed={t.loginFailed}
          apiDown={t.apiDown}
        />
      </div>

      <a
        href={`/api/lang?to=${lang === "ar" ? "en" : "ar"}&next=${encodeURIComponent("/login")}`}
        className="mt-6 self-start text-sm text-cyan-400 hover:underline"
      >
        {t.switchLanguage}
      </a>
    </main>
  );
}
