# API keys

A key lets a script or another system act inside one organisation without a
person's password.

## Making one

`POST /api/v1/api-keys` with `{"name": "...", "scope": "read"}` needs
`user.manage`. The response carries the secret once, prefixed `dhk_`, with the
sentence saying so. Only a SHA-256 hash is stored, and the first twelve
characters are kept as a prefix so a person can tell two keys apart in the list
without either key being readable again.

`GET /api/v1/api-keys` lists the keys with their prefix, scope, creation time,
last use and revocation, never the secret. `DELETE /api/v1/api-keys/{id}`
revokes one; a revoked key is refused with 401 from its next request.

## Scopes

| Scope | What it carries |
| --- | --- |
| `read` | every permission the person who made the key holds, minus everything that changes something |
| `write` | the same permissions the person holds, minus `decision.approve` |

The changing permissions a read key never gets are listed in
`app/modules/identity/api_keys.py` (`CHANGING`) rather than inferred from a
name suffix, because some reading permissions are not named `.read`.

No key of either scope carries `decision.approve`. A recommendation is accepted
by a person; that is the rule the decision module is built on, and a credential
for a machine is not a person.

## Known limit

The data module guards its reads with `data.import`, the same permission that
guards importing. A read key therefore cannot list datasets; it can read
decisions, analytics, reports and everything else whose read permission is
separate. An integration that must read datasets needs a `write` key, which is
wider than it should be. Splitting `data.import` into an import permission and
a read permission is the fix, and it touches every data route, so it is named
here rather than done quietly.

## What is not built

- Expiry set in the interface. The column exists and an expired key is refused;
  nothing sets it yet.
- Per-key rate limits.
- A key that acts as one person without their role: the key inherits the role
  of the person who made it, so a key is only ever as powerful as its maker.

## The page

`/integrations` in the navigation lists the keys with their prefix, scope,
last use and state, makes a key and shows the secret once with a copy button,
and revokes one. The webhook half of the same page registers a receiver, shows
its signing secret once, lists its deliveries, and removes it.
