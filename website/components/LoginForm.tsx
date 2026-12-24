"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

type Props = {
  email: string;
  password: string;
  submit: string;
  busy: string;
  failed: string;
  apiDown: string;
};

export default function LoginForm(props: Props) {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const form = new FormData(event.currentTarget);
    try {
      const response = await fetch("/api/session", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email: String(form.get("email") ?? ""),
          password: String(form.get("password") ?? ""),
        }),
      });
      if (response.ok) {
        router.replace("/dashboard");
        router.refresh();
        return;
      }
      const payload = await response.json().catch(() => ({}));
      setError(payload?.error === "api_unreachable" ? props.apiDown : props.failed);
    } catch {
      setError(props.apiDown);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="mt-8 flex flex-col gap-4">
      <label className="flex flex-col gap-1.5 text-sm">
        <span className="text-slate-400">{props.email}</span>
        <input
          name="email"
          type="email"
          required
          autoComplete="username"
          dir="ltr"
          className="rounded-xl border border-white/10 bg-navy-900 px-4 py-2.5 text-slate-100 outline-none focus:border-electric-500"
        />
      </label>
      <label className="flex flex-col gap-1.5 text-sm">
        <span className="text-slate-400">{props.password}</span>
        <input
          name="password"
          type="password"
          required
          autoComplete="current-password"
          dir="ltr"
          className="rounded-xl border border-white/10 bg-navy-900 px-4 py-2.5 text-slate-100 outline-none focus:border-electric-500"
        />
      </label>
      {error ? (
        <p className="rounded-xl bg-red-500/10 px-4 py-2.5 text-sm text-red-300">{error}</p>
      ) : null}
      <button
        type="submit"
        disabled={busy}
        className="mt-2 rounded-xl bg-electric-500 px-4 py-2.5 text-sm font-medium text-white hover:bg-electric-400 disabled:opacity-60"
      >
        {busy ? props.busy : props.submit}
      </button>
    </form>
  );
}
