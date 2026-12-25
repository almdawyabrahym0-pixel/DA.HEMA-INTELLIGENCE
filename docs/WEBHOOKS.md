# Webhooks

A webhook tells another system that something happened here, without that
system asking.

## Registering

`POST /api/v1/webhooks` with `{"url": "https://...", "events": ["decision.approved"]}`
needs `user.manage`. The URL must start with `http://` or `https://`, and the
event must be one this build emits:

| Event | When |
| --- | --- |
| `decision.proposed` | a decision was proposed, by a person or by detection |
| `decision.approved` | a person accepted a decision |
| `decision.rejected` | a person refused a decision |
| `decision.completed` | a decision was closed with an outcome |
| `order.sent` | a purchase order left through a configured transport |
| `alert.raised` | a KPI measured at warning or critical |

The response carries the signing secret once. `GET /api/v1/webhooks` lists the
receivers without their secrets, `GET /api/v1/webhooks/{id}/deliveries` shows
what was sent and what came back, and `DELETE /api/v1/webhooks/{id}` removes
one.

## What a receiver gets

A POST with a JSON body:

```json
{"event": "decision.approved", "sent_at": "2026-12-25T01:52:48+00:00",
 "data": {"id": "...", "title": "...", "status": "approved"}}
```

and three headers: `X-DAHEMA-Event`, `Content-Type: application/json`, and
`X-DAHEMA-Signature`, which is `sha256=` followed by the HMAC-SHA256 of the
exact bytes sent, keyed with that webhook's own secret. A receiver verifies the
signature before trusting the body; that is what makes the message provable
rather than merely plausible.

## Failure behaviour

A delivery is attempted once, and every attempt is recorded with its status
code or its error. A receiver that is down never stops the action that caused
the event: the decision is approved whether or not the endpoint answered, and
the failure is visible in the delivery list.

## What is not built

- Retries with backoff, and a dead-letter queue. A failed delivery is recorded,
  not retried.
- Delivery from a background worker: the attempt happens inside the request
  that caused the event, with a five-second timeout.
- Per-webhook filtering beyond the event name.

## The page

`/integrations` lists registered webhooks with their events, registers one from
a URL and a set of event checkboxes, shows the signing secret once, shows the
delivery history of any receiver, and removes one.
