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

## What is not built

- Notifying anyone that a decision is waiting. There is no mail path yet.
- Executing an approved decision: nothing is sent to a supplier or a purchasing system.
- Editing a proposal after it is made; a changed plan is a new proposal.
- Expiry of stale proposals.
