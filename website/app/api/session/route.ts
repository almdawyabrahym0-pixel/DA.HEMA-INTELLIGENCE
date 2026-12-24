import { NextResponse } from "next/server";
import { API_URL, SESSION_COOKIE } from "@/lib/session";

export async function POST(request: Request) {
  let body: { email?: string; password?: string };
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ error: "invalid_body" }, { status: 400 });
  }
  if (!body.email || !body.password) {
    return NextResponse.json({ error: "missing_credentials" }, { status: 400 });
  }

  let upstream: Response;
  try {
    upstream = await fetch(`${API_URL}/api/v1/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email: body.email, password: body.password }),
      cache: "no-store",
    });
  } catch {
    return NextResponse.json({ error: "api_unreachable" }, { status: 502 });
  }

  const payload = await upstream.json().catch(() => ({}));
  if (!upstream.ok) {
    const status = upstream.status === 401 || upstream.status === 403 ? upstream.status : 502;
    return NextResponse.json(
      { error: payload?.error?.message ?? "login_failed", status: upstream.status },
      { status },
    );
  }

  const response = NextResponse.json({ ok: true, principal: payload.principal });
  response.cookies.set(SESSION_COOKIE, payload.access_token as string, {
    httpOnly: true,
    sameSite: "lax",
    path: "/",
    maxAge: 60 * 60 * 12,
  });
  return response;
}

export async function DELETE(request: Request) {
  const cookie = request.headers.get("cookie") ?? "";
  const match = cookie.match(/dahema_session=([^;]+)/);
  if (match) {
    await fetch(`${API_URL}/api/v1/auth/logout`, {
      method: "POST",
      headers: { Authorization: `Bearer ${match[1]}` },
      cache: "no-store",
    }).catch(() => undefined);
  }
  const response = NextResponse.json({ ok: true });
  response.cookies.set(SESSION_COOKIE, "", { path: "/", maxAge: 0 });
  return response;
}
