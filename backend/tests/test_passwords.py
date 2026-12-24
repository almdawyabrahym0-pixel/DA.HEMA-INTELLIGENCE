"""Password hashing policy."""

from __future__ import annotations

import pytest

from app.modules.identity.security import (
    WeakPasswordError,
    hash_password,
    needs_rehash,
    verify_password,
)


def test_hash_is_argon2id():
    digest = hash_password("a long enough password")
    assert digest.startswith("$argon2id$")


def test_hash_never_contains_the_password():
    password = "a long enough password"
    assert password not in hash_password(password)


def test_verify_accepts_the_right_password_and_rejects_others():
    digest = hash_password("a long enough password")
    assert verify_password(digest, "a long enough password") is True
    assert verify_password(digest, "a long enough passworD") is False


def test_each_hash_uses_a_fresh_salt():
    assert hash_password("a long enough password") != hash_password("a long enough password")


def test_short_passwords_are_refused():
    with pytest.raises(WeakPasswordError):
        hash_password("short")


def test_needs_rehash_flags_a_foreign_hash():
    assert needs_rehash(hash_password("a long enough password")) is False
    assert needs_rehash("not-a-hash") is True


def test_verify_handles_a_corrupt_hash():
    assert verify_password("not-a-hash", "anything") is False
