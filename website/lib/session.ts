import { cookies } from "next/headers";

export const SESSION_COOKIE = "dahema_session";
export const LANG_COOKIE = "dahema_lang";
export const API_URL = process.env.DAHEMA_API_URL ?? "http://127.0.0.1:8000";

export type Principal = {
  user_id: string;
  email: string;
  organization_id: string;
  role: string;
  permissions: string[];
};

export async function currentToken(): Promise<string | null> {
  const store = await cookies();
  return store.get(SESSION_COOKIE)?.value ?? null;
}

export async function currentPrincipal(): Promise<Principal | null> {
  const token = await currentToken();
  if (!token) return null;
  try {
    const response = await fetch(`${API_URL}/api/v1/auth/me`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
    if (!response.ok) return null;
    return (await response.json()) as Principal;
  } catch {
    return null;
  }
}

export async function currentLang(): Promise<"en" | "ar"> {
  const store = await cookies();
  return store.get(LANG_COOKIE)?.value === "ar" ? "ar" : "en";
}
