# Decision records

A decision record is the bridge between an engine and a person: the engine
proposes, a named human with approval rights decides, and the evidence stays
attached to the decision afterwards.

## States

`proposed` → `approved` or `rejected`. A decision can be made once: a second
attempt returns `409 Conflict` and says what the decision already is. The record
stores who proposed it, who decided it, when, and their note.

## What is stored

The whole engine payload as it was at proposal time (objective, allocation,
binding constraints, sensitivity, solver status), plus a title and a one-line
summary. Because the payload is stored rather than recomputed, an approval
always refers to the numbers the approver saw.

## Permissions

| Action | Permission | Roles that hold it |
| --- | --- | --- |
| Propose | `optimization.run` | owner, administrator, analyst |
| Read | `decision.read` | every role |
| Approve or reject | `decision.approve` | owner, administrator, executive |

An analyst cannot approve their own proposal, and there is a test that proves it.

## Endpoints

| Method | Path | What |
| --- | --- | --- |
| POST | `/api/v1/decisions` | Propose |
| GET | `/api/v1/decisions?status=proposed` | List, optionally filtered |
| GET | `/api/v1/decisions/{id}` | One record with its evidence |
| POST | `/api/v1/decisions/{id}/approve` | Approve |
| POST | `/api/v1/decisions/{id}/reject` | Reject |

Every transition is audited: `decision.proposed`, `decision.approved`,
`decision.rejected`.

## The page

`/decisions` runs the purchase plan, shows the result with its binding
constraint and sensitivity, offers "Propose as a decision", and lists the
records with their owner, state and outcome. Each row carries the actions its
state allows: approve or reject while proposed, assign an owner, start, and
complete with an outcome. A "Find issues" panel runs detection against a
chosen dataset. English and Arabic.

## Who owns a decision, and what happened

Approval is not the end. A record carries an accountable person, an
execution state and an outcome.

| State | Meaning |
| --- | --- |
| `proposed` | waiting for a person with approval rights |
| `approved` | accepted, nobody has started |
| `in_progress` | work has begun |
| `completed` | finished, with an outcome value or a note |
| `rejected` | refused, with a reason |

`POST /api/v1/decisions/{id}/assign` names the accountable person.
`/start` moves an approved record to `in_progress`. `/complete` takes
`outcome_value` and `outcome_note`; one of the two is required, so a
completed decision never lands blank. `/revise` records a new value against
the same decision instead of editing history, and `/revisions` lists them.
Every step is audited and every revision keeps the value it replaced.

## Detection

`POST /api/v1/decisions/detect` reads a dataset and proposes what the data
itself shows is wrong: an item at or below its reorder point becomes a
restock proposal with the quantity that covers the shortfall, and a dataset
with duplicate rows or a named column that is empty becomes a cleanup
proposal. Detection only proposes. It never approves, it never writes to a
source, and running it twice does not duplicate the list: a proposal that is
still open for the same cause is skipped.

## Telling someone a decision is waiting

Proposing a decision, by hand or by detection, notifies every person in the
organisation whose role holds `decision.approve`. Each message is a row in
`notifications` whether or not it could be delivered:

| Status | Meaning |
| --- | --- |
| `queued` | written, not attempted |
| `sent` | delivered over the configured transport |
| `not_configured` | no transport on this installation; the text is kept |
| `failed` | the transport refused it, with its reason |

`GET /api/v1/notifications` lists them for the caller, `?unread_only=true`
narrows it, `POST /api/v1/notifications/{id}/read` records that it was read,
and `GET /api/v1/notifications/{id}/eml` returns the message as a file to send
from any mail client. `POST /api/v1/decisions/{id}/notify` sends again, for a
reminder.

## Ordering at the supplier

An approved decision can become a purchase order, in two separate acts.

`POST /api/v1/decisions/{id}/order` copies the approved allocation into an
order: sku, quantity, unit cost and line total, with the total on the order.
The lines are copied from the payload the approver saw, never recomputed, and
nothing leaves this machine. Preparing twice returns the same order rather than
a second one.

`POST /api/v1/orders/{id}/confirm` is the act of a person saying send it. The
message leaves only when this installation has a mail transport configured and
the order carries a supplier address. Otherwise the order stays `confirmed`,
says why, and `GET /api/v1/orders/{id}/eml` hands over the message to send by
hand. Only an approved or in-progress decision can be ordered, and a decision
with no purchase lines is refused.

Executing a purchase is a different permission from approving one:
`decision.approve` accepts the recommendation, `procurement.write` places the
order. An executive who approves does not thereby order.

## A proposal that nobody decides

Every proposal carries a review window: `expires_at`, fourteen days from the
moment it is proposed. An approval is an approval of the numbers the approver
saw, and those numbers stop being true; a recommendation about last quarter's
stock is not a decision about today's.

- Reading the list closes what is past its window, so the page never shows a
  proposal that can no longer be approved.
- Approving one is refused (`409`) and says why: propose it again with current
  numbers.
- `POST /api/v1/decisions/expire` runs the sweep on its own and returns the ids
  it closed.
- Only `proposed` rows expire. An approved, rejected, started or completed
  decision is never touched, and a row written before the window existed
  (`expires_at` null) is left alone.
- Every closure is audited as `decision.expired`.

## What is not built

- A supplier directory, or a connection to a supplier's own ordering system:
  the order goes out as a message to an address a person types.
- Retrying a failed send automatically.
- Editing a proposal after it is made; a changed plan is a new proposal, and
  `/revise` records it against the same decision instead of editing history.
