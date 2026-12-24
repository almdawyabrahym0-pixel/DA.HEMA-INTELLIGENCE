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
records with approve and reject buttons. English and Arabic.

## What is not built

- Notifying anyone that a decision is waiting. There is no mail path yet.
- Executing an approved decision: nothing is sent to a supplier or a purchasing system.
- Editing a proposal after it is made; a changed plan is a new proposal.
- Expiry of stale proposals.
