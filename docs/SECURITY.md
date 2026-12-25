# Sessions and request forgery

## Where the session lives

Signing in sets two cookies and returns the token in the response body:

| Cookie | httpOnly | Purpose |
| --- | --- | --- |
| `dahema_session` | yes | The session token. No script on the page can read it. |
| `dahema_csrf` | no | A random token that must be echoed in the `X-CSRF-Token` header on every state-changing request. |

Both are `SameSite=Lax`, `Path=/`, and last twelve hours. `secure=True` is the
correct setting as soon as the app is served over HTTPS; it is off here because
the local install runs on plain `http://127.0.0.1`.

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

## What this does not cover

- No `Secure` flag yet, because the local install is plain HTTP.
- The session cookie is not bound to a device or IP.
- There is no refresh-token rotation; a session lasts twelve hours or until logout.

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
