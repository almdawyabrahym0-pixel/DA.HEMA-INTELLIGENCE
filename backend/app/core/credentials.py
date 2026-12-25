"""Encryption for stored credentials.

A connector's password is stored encrypted, never in clear text. The key is
derived from the deployment's own secret key with PBKDF2-HMAC-SHA256, so a database
backup on its own does not open a customer's source database: an attacker also
needs the secret from the environment.

What this does not do, said plainly: it does not protect against someone who
can read both the database and the environment. It protects against a stolen
backup, a copied database file, and an accidental dump pasted into a ticket.
"""

from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

PREFIX = "v1:"
_SALT = b"dahema-source-credentials-v1"


class CredentialError(ValueError):
    """A stored credential cannot be read with the current key."""


def _key(secret: str) -> bytes:
    if not secret:
        raise CredentialError(
            "The deployment has no secret key, so a source password cannot be encrypted or read."
        )
    derived = hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"), _SALT, 100_000, dklen=32)
    return base64.urlsafe_b64encode(derived)


def encrypt(secret: str, plaintext: str) -> str:
    """Encrypt one value, returning a string that carries its format version."""

    token = Fernet(_key(secret)).encrypt(plaintext.encode("utf-8"))
    return PREFIX + token.decode("ascii")


def decrypt(secret: str, stored: str) -> str:
    """Read a value written by :func:`encrypt`.

    A value that was encrypted with a different secret key cannot be read, and
    that is reported rather than guessed at: silently trying a wrong password
    against a customer's database is worse than saying the key changed.
    """

    if not stored.startswith(PREFIX):
        raise CredentialError("This stored credential is not in a format this build can read.")
    try:
        return Fernet(_key(secret)).decrypt(stored[len(PREFIX):].encode("ascii")).decode("utf-8")
    except InvalidToken as error:
        raise CredentialError(
            "This stored credential cannot be read with the current secret key. "
            "The key changed since it was saved; save the source again."
        ) from error
