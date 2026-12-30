"""In-process rate limiting for the routes that can be abused.

It exists because password guessing against a local product is still password
guessing, and because a public sign-up or a reset request is a free way to make
this process do expensive work. The limiter is deliberately simple and honest
about its limits: the counters live in this process, so they reset when the
process restarts and they are not shared between several workers. That is enough
for the single-process deployment this product runs in, and it is written down
here rather than implied.

Each route that is limited names a policy. A policy is a fixed number of
attempts inside a fixed window, and every policy keeps its own counters, so ten
failed sign-ins never lock a person out of resetting their password. The key is
the client address plus whatever identifies the attempt (the email being tried,
the reset token, the invitation token), so one attacker cannot lock out every
account from one address, and one address cannot be used to walk a list of
accounts.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from fastapi import HTTPException, Request, status

LOGIN_WINDOW_SECONDS = 300
LOGIN_MAX_ATTEMPTS = 10
RESET_AFTER_SUCCESS = True


@dataclass(frozen=True)
class Policy:
    """How many attempts one key may make inside one window."""

    name: str
    limit: int
    window_seconds: int

    def __str__(self) -> str:  # pragma: no cover - debugging aid
        return f"{self.name}({self.limit}/{self.window_seconds}s)"


# The routes that are limited, and why each one is on the list.
POLICIES: dict[str, Policy] = {
    # Guessing a password: the original case.
    "login": Policy("login", LOGIN_MAX_ATTEMPTS, LOGIN_WINDOW_SECONDS),
    # Asking for a reset link sends mail and writes a token: cheap to spam,
    # expensive to the address that receives it.
    "password_reset_request": Policy("password_reset_request", 5, 900),
    # Guessing a reset token. The token is long, but a limiter makes the
    # attempt cost something even so.
    "password_reset_confirm": Policy("password_reset_confirm", 10, 900),
    # Creating accounts: one address should not be able to make many.
    "signup": Policy("signup", 5, 3600),
    # The break-glass owner claim: the most valuable single guess in the app.
    "owner_claim": Policy("owner_claim", 5, 3600),
    # Accepting an invitation: the token is the only secret in the link.
    "invitation_accept": Policy("invitation_accept", 10, 900),
    # Minting an API key is a credential-creating action.
    "api_key_create": Policy("api_key_create", 20, 3600),
    # Sending invitations and changing roles are the two ways one account
    # grows its reach over other people's access.
    "member_invite": Policy("member_invite", 20, 3600),
    "member_role_change": Policy("member_role_change", 30, 3600),
    # Changing a password from inside a session: the current password is
    # typed again here, so it is a guessing surface too.
    "password_change": Policy("password_change", 10, 900),
}


@dataclass
class Attempts:
    stamps: list[float] = field(default_factory=list)


class RateLimiter:
    """A sliding window of attempts per key."""

    def __init__(self, *, window_seconds: int = LOGIN_WINDOW_SECONDS, limit: int = LOGIN_MAX_ATTEMPTS) -> None:
        self.window_seconds = window_seconds
        self.limit = limit
        self._attempts: dict[str, Attempts] = {}

    def _prune(self, key: str, now: float) -> Attempts:
        record = self._attempts.setdefault(key, Attempts())
        cutoff = now - self.window_seconds
        record.stamps = [stamp for stamp in record.stamps if stamp > cutoff]
        return record

    def blocked(self, key: str) -> bool:
        now = time.monotonic()
        record = self._prune(key, now)
        return len(record.stamps) >= self.limit

    def retry_after(self, key: str) -> int:
        now = time.monotonic()
        record = self._prune(key, now)
        if len(record.stamps) < self.limit:
            return 0
        oldest = min(record.stamps)
        return max(1, int(self.window_seconds - (now - oldest)))

    def record_failure(self, key: str) -> None:
        now = time.monotonic()
        record = self._prune(key, now)
        record.stamps.append(now)

    def reset(self, key: str) -> None:
        self._attempts.pop(key, None)

    def clear(self) -> None:
        self._attempts.clear()


# One limiter per policy, created on first use.
_limiters: dict[str, RateLimiter] = {}


def limiter_for(policy: Policy | str) -> RateLimiter:
    """The limiter that counts attempts for this policy."""

    resolved = POLICIES[policy] if isinstance(policy, str) else policy
    limiter = _limiters.get(resolved.name)
    if limiter is None:
        limiter = RateLimiter(
            window_seconds=resolved.window_seconds, limit=resolved.limit
        )
        _limiters[resolved.name] = limiter
    return limiter


def clear_all() -> None:
    """Drop every counter. Used by the tests, and by nothing else."""

    for limiter in _limiters.values():
        limiter.clear()
    login_limiter.clear()


def client_address(request: Request | None) -> str:
    if request is None:
        return "unknown"
    client = request.client
    return (client.host if client else None) or "unknown"


def attempt_key(request: Request | None, policy: Policy | str, *parts: str) -> str:
    """The counter a request falls under: the address plus what it is trying.

    ``parts`` identifies the thing being attempted (an email, a token). The
    policy name is part of the key so two policies never share a counter.
    """

    resolved = POLICIES[policy] if isinstance(policy, str) else policy
    tail = "::".join(part.strip().lower() for part in parts if part)
    return f"{resolved.name}::{client_address(request)}::{tail}"


def check(request: Request | None, policy: Policy | str, *parts: str) -> str:
    """Raise 429 when this key has used up its attempts; return the key."""

    resolved = POLICIES[policy] if isinstance(policy, str) else policy
    limiter = limiter_for(resolved)
    key = attempt_key(request, resolved, *parts)
    if limiter.blocked(key):
        retry_after = limiter.retry_after(key)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many attempts. Wait a few minutes and try again.",
            headers={"Retry-After": str(retry_after)},
        )
    return key


def record(request: Request | None, policy: Policy | str, *parts: str) -> str:
    """Count one attempt against this key."""

    resolved = POLICIES[policy] if isinstance(policy, str) else policy
    key = attempt_key(request, resolved, *parts)
    limiter_for(resolved).record_failure(key)
    return key


def reset(request: Request | None, policy: Policy | str, *parts: str) -> None:
    resolved = POLICIES[policy] if isinstance(policy, str) else policy
    limiter_for(resolved).reset(attempt_key(request, resolved, *parts))


def retry_after(request: Request | None, policy: Policy | str, *parts: str) -> int:
    resolved = POLICIES[policy] if isinstance(policy, str) else policy
    return limiter_for(resolved).retry_after(attempt_key(request, resolved, *parts))


# --- the sign-in limiter, kept as its own name ---------------------------------
# The login route predates the policy table and the tests reach for this object
# directly. It is the "login" policy's limiter, not a second set of counters.
login_limiter = limiter_for(POLICIES["login"])


def login_key(ip_address: str | None, email: str) -> str:
    return f"{(ip_address or 'unknown').strip()}::{email.strip().lower()}"


# --- the shared store ---------------------------------------------------------
# The counters above live in this process: they reset on a restart and two
# workers do not see each other's attempts. The routes therefore count in the
# database, which is the one thing every worker shares and that survives a
# restart.
#
# The counter is written on the request's own session and committed at once, so
# it survives the rollback that follows a refused request (a 401 must still
# count). A second connection is deliberately not used: on SQLite it would wait
# on the request's own write lock, which turns every failed sign-in into a
# multi-second stall. If the database cannot take the row, the in-process
# limiter still counts, so the route degrades to the older behaviour instead of
# failing.

from datetime import datetime as _datetime, timedelta as _timedelta, timezone as _timezone


def _cutoff(policy: "Policy", now=None) -> _datetime:
    moment = now or _datetime.now(_timezone.utc)
    return moment - _timedelta(seconds=policy.window_seconds)


def _resolve(policy: "Policy | str") -> "Policy":
    return POLICIES[policy] if isinstance(policy, str) else policy


def shared_count(session, request: Request | None, policy: Policy | str, *parts) -> int:
    """How many attempts this key has inside the window, from the database."""

    from sqlalchemy import func, select

    from app.modules.identity.models import RateLimitHit

    resolved = _resolve(policy)
    key = attempt_key(request, resolved, *parts)
    return int(
        session.scalar(
            select(func.count())
            .select_from(RateLimitHit)
            .where(
                RateLimitHit.key == key,
                RateLimitHit.created_at >= _cutoff(resolved),
            )
        )
        or 0
    )


def shared_check(session, request: Request | None, policy: Policy | str, *parts) -> str:
    """Raise 429 when the database says this key is out of attempts."""

    resolved = _resolve(policy)
    limiter = limiter_for(resolved)
    key = attempt_key(request, resolved, *parts)
    try:
        used = shared_count(session, request, resolved, *parts)
    except Exception:  # the database is the better counter; the process is the fallback
        if limiter.blocked(key):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many attempts. Wait a few minutes and try again.",
                headers={"Retry-After": str(limiter.retry_after(key))},
            )
        return key
    if used >= resolved.limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many attempts. Wait a few minutes and try again.",
            headers={"Retry-After": str(resolved.window_seconds)},
        )
    return key


def shared_record(session, request: Request | None, policy: Policy | str, *parts) -> None:
    """Count one attempt in the database, and prune what has expired."""

    from sqlalchemy import delete

    from app.modules.identity.models import RateLimitHit

    resolved = _resolve(policy)
    key = attempt_key(request, resolved, *parts)
    limiter_for(resolved).record_failure(key)
    try:
        session.execute(
            delete(RateLimitHit).where(RateLimitHit.created_at < _cutoff(resolved))
        )
        session.add(
            RateLimitHit(
                policy=resolved.name,
                key=key,
                created_at=_datetime.now(_timezone.utc),
            )
        )
        session.commit()
    except Exception:
        session.rollback()


def shared_reset(session, request: Request | None, policy: Policy | str, *parts) -> None:
    """Clear this key's attempts, for example after a successful sign-in."""

    from sqlalchemy import delete

    from app.modules.identity.models import RateLimitHit

    resolved = _resolve(policy)
    key = attempt_key(request, resolved, *parts)
    limiter_for(resolved).reset(key)
    try:
        session.execute(delete(RateLimitHit).where(RateLimitHit.key == key))
        session.commit()
    except Exception:
        session.rollback()


def clear_shared(session) -> None:
    """Delete every stored counter. Used by the tests, and by nothing else."""

    from sqlalchemy import delete

    from app.modules.identity.models import RateLimitHit

    try:
        session.execute(delete(RateLimitHit))
        session.commit()
    except Exception:
        session.rollback()


def purge_expired(session) -> int:
    """Delete rows no policy can still be counting. Returns how many went."""

    from sqlalchemy import delete

    from app.modules.identity.models import RateLimitHit

    longest = max(policy.window_seconds for policy in POLICIES.values())
    try:
        result = session.execute(
            delete(RateLimitHit).where(
                RateLimitHit.created_at < _cutoff(Policy("all", 1, longest))
            )
        )
        session.commit()
        return int(result.rowcount or 0)
    except Exception:
        session.rollback()
        return 0
