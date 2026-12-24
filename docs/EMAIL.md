# Emailing a report

The application can send a report by email, but only when a mail server is
configured on the machine it runs on. There is no hosted mail service here and
no shared credential: sending is off until the owner of the installation fills
in their own settings.

## Settings

Read from `.env` in the project root (or from the environment), all with the
`DAHEMA_` prefix the rest of the configuration uses:

| Variable | Meaning |
| --- | --- |
| `DAHEMA_SMTP_HOST` | The mail server, for example `smtp.gmail.com` |
| `DAHEMA_SMTP_PORT` | `587` for STARTTLS, `465` for implicit TLS servers |
| `DAHEMA_SMTP_USER` | The account that authenticates |
| `DAHEMA_SMTP_PASSWORD` | Its password. For Gmail this is an app password, not the normal one |
| `DAHEMA_SMTP_FROM` | The From address written on the message |
| `DAHEMA_SMTP_STARTTLS` | `true` for port 587, `false` for a plain local relay |

Sending is enabled only when `DAHEMA_SMTP_HOST` and `DAHEMA_SMTP_FROM` are both
set. With either missing, the send action refuses with
`smtp_not_configured` and points at the `.eml` download, which needs no server.

## What gets sent

The same message the `.eml` export produces: subject `Report: <name>`, the
summary and key figures in the body, the forecast note, and the PDF attached.
Every attempt is audited as `report.emailed` with the recipient and either
`sent` or `failed` and the reason.

## Endpoints

| Method | Path | What |
| --- | --- | --- |
| POST | `/api/v1/reports/{id}/send` | Body `{"to": "...", "note": "..."}`; sends, or refuses when unconfigured |
| GET | `/api/v1/reports/{id}/email.eml?to=&sender=` | The same message as a file to send from a mail client |

## How it was tested

Against a local SMTP sink in the test suite, never a real provider: one test
asserts the refusal when nothing is configured, one starts a sink on a free
port, sends a report to it, and checks the envelope, the subject, the note and
that the attached part is a real PDF. What that proves is that the client speaks
SMTP correctly and the message is well formed. It does not prove that a
particular provider will accept a particular account, which only the owner's own
first send can show.
