import { NextResponse } from "next/server";
import { LANG_COOKIE } from "@/lib/session";

export async function GET(request: Request) {
  const url = new URL(request.url);
  const lang = url.searchParams.get("to") === "ar" ? "ar" : "en";
  const next = url.searchParams.get("next") ?? "/dashboard";
  const response = NextResponse.redirect(new URL(next, url.origin));
  response.cookies.set(LANG_COOKIE, lang, {
    path: "/",
    maxAge: 60 * 60 * 24 * 365,
    sameSite: "lax",
  });
  return response;
}
