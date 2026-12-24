"use client";

import { usePathname } from "next/navigation";

export default function LanguageToggle({ label, current }: { label: string; current: "en" | "ar" }) {
  const pathname = usePathname() || "/dashboard";
  const target = current === "ar" ? "en" : "ar";
  return (
    <a
      href={`/api/lang?to=${target}&next=${encodeURIComponent(pathname)}`}
      className="rounded-xl border border-white/10 px-3 py-1.5 text-sm text-slate-300 hover:bg-white/5"
    >
      {label}
    </a>
  );
}
