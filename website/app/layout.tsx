import type { Metadata } from "next";
import "./globals.css";
import { currentLang } from "@/lib/session";

export const metadata: Metadata = {
  title: "DA.HEMA Intelligence",
  description: "Turn business data into smarter decisions.",
};

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const lang = await currentLang();
  return (
    <html lang={lang} dir={lang === "ar" ? "rtl" : "ltr"}>
      <body>{children}</body>
    </html>
  );
}
