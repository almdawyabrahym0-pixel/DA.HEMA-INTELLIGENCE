# Sessions and request forgery

## Where the session lives

Signing in sets two cookies and returns the token in the response body:

| Cookie | httpOnly | Purpose |
| --- | --- | --- |
| `dahema_session` | yes | The session token. No script on the page can read it. |
| `dahema_csrf` | no | A random token that must be echoed in the `X-CSRF-Token` header on every state-changing request. |

Both are `SameSite=Lax` by default (`DAHEMA_COOKIE_SAMESITE=strict` tightens
it), `Path=/`, and last twelve hours at most. `Secure` is switched on at
start-up when the environment is `production` or `staging`, or whenever the
public address is `https://`, so a host that never sets `DAHEMA_ENVIRONMENT` is
not left sending the session cookie over plain HTTP.

A session is a row, and it has three lifetimes: the absolute one
(`DAHEMA_SESSION_TTL_HOURS`, twelve hours), an idle one
(`DAHEMA_SESSION_IDLE_MINUTES`, two hours - a session nobody uses is closed on
its next attempt), and rotation (`DAHEMA_SESSION_ROTATE_MINUTES`). A password
change closes every session for that account, including the one that asked for
it, and hands back a fresh one; `POST /api/v1/auth/refresh` swaps a token for a
new one and revokes the old row; `GET /api/v1/auth/sessions` lists the caller's
live sessions and `DELETE /api/v1/auth/sessions/{id}` closes one of their own.

The response body still carries `access_token` for API clients and for the
Swagger page. That is deliberate: scripts and integrations use the bearer
header, browsers use the cookie.

## How forgery is blocked

A request authenticated by the cookie may change state (`POST`, `PUT`, `PATCH`,
`DELETE`) only when the `X-CSRF-Token` header matches the `dahema_csrf` cookie.
A page on another origin can send the cookie but cannot read it or set the
header, so its writes are refused with `403` and a `missing or invalid CSRF
token` message.

Requests authenticated by the bearer header are not cookie-driven and need no
CSRF token. That is why the API and the tests keep working unchanged.

## Rate limiting

The routes worth abusing are limited, each on its own policy: sign-in (10 in five
minutes), signup, the reset request, the reset token check, the first-run owner
setup and the break-glass claim, invitation accept, invitation create, API key
creation, role changes and the password change. A refusal is `429` with
`Retry-After`.

The counters are rows in `rate_limit_hits`, written on the request's own session
and committed before the request can fail, so a refused sign-in is still counted,
a restart does not hand anyone a clean slate, and two workers on the same
database count the same attempts. If the database cannot take the row the
in-process limiter still counts, so the route degrades rather than failing.

## What this does not cover

- The session cookie is not bound to a device or IP.
- No two-factor authentication.
- No penetration test by anyone outside this repository.
- The rate limiter is per key and per policy, not a global cap: a distributed
  attacker with many addresses is not stopped by it.

## Members and access

`GET /api/v1/members` lists the people in the organisation with their role,
their membership status and their last sign-in; it needs `user.read`.
`PATCH /api/v1/members/{id}/role`, `POST /api/v1/members/{id}/suspend` and
`POST /api/v1/members/{id}/reactivate` need `user.manage`.

The principal is resolved from the membership on every request, so a role
change or a suspension takes effect on that person's next call; nothing is
cached to go stale.

Three things are refused, because an organisation must not be able to lock
itself out: nobody changes their own role, nobody suspends themselves, and the
last active owner cannot be demoted or suspended. Each refusal is a 400 with
the reason, and every accepted change is written to the audit trail as
`member.role_changed`, `member.suspended` or `member.reactivated` with the
before and after values.
