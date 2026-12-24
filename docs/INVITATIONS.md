# Invitations

An owner or administrator invites someone by email. The invitation is a random
token, stored only as a SHA-256 hash, valid for seven days and usable once.

| Method | Path | Who | What |
| --- | --- | --- | --- |
| POST | `/api/v1/invitations` | `user.manage` | Create an invitation; the response carries the one-time link |
| GET | `/api/v1/invitations` | `user.manage` | Pending invitations for the caller's organisation |
| DELETE | `/api/v1/invitations/{id}` | `user.manage` | Revoke |
| GET | `/api/v1/invitations/{token}/preview` | public | Email, organisation and role, so the page can show who is joining what |
| POST | `/api/v1/invitations/{token}/accept` | public | Set a name and password, join the organisation, and sign in |

Accepting creates the account if the person is new, or attaches an existing
account to the organisation, then marks the invitation used and signs the person
in with the same httpOnly session cookie as a normal login.

Ownership cannot be invited: `owner` is refused, because ownership is transferred
rather than granted by link. An invitation for someone who is already a member
is refused too.

The acceptance page is `/invite/{token}`: it previews the invitation, takes a
name and a password of at least ten characters, and lands the person on `/app`.

## Not built

- Sending the invitation email. The link is returned in the API response and
  shown to the inviter, who can pass it on. Mail delivery is part of the report
  delivery work, not this.
