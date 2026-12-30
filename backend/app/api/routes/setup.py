"""First-run setup: create the owner account from the browser.

A hosted install has no terminal to run scripts/create_owner.py in, so the same
job is offered as a page. It is available only while the database has no users
at all, and it closes itself the moment one exists.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.ratelimit import shared_check as rate_check, shared_record as rate_record
from app.modules.identity.auth import create_organization, create_user
from app.modules.identity.models import User

router = APIRouter(prefix="/setup", tags=["setup"])

MIN_PASSWORD = 10


class SetupRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    full_name: str = Field(min_length=1, max_length=160)
    organization: str = Field(min_length=1, max_length=160)
    password: str = Field(min_length=MIN_PASSWORD, max_length=256)


class SetupStatus(BaseModel):
    needed: bool


def _users_exist(session: Session) -> bool:
    return bool(session.scalar(select(func.count()).select_from(User)))


@router.get("", summary="Is this installation still waiting for its first account?")
def setup_status(session: Session = Depends(get_db)) -> SetupStatus:
    return SetupStatus(needed=not _users_exist(session))


@router.post("", status_code=status.HTTP_201_CREATED, summary="Create the first owner account")
def run_setup(payload: SetupRequest, request: Request, session: Session = Depends(get_db)) -> dict:
    """The first account is created once, and the route closes behind it.

    While it is open it is the most valuable thing to reach in the app, so the
    attempts are counted per address: a script cannot walk it in a loop.
    """

    rate_check(session, request, "owner_claim", "setup")
    rate_record(session, request, "owner_claim", "setup")
    if _users_exist(session):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This installation already has an account. Sign in instead.",
        )
    # Roles and permissions must exist before an owner can be created. Seeding is
    # idempotent, so this is safe even when the start command already ran it.
    from app.modules.identity.seed import seed_reference_data

    seed_reference_data(session)
    session.flush()

    if "@" not in payload.email:
        raise HTTPException(status_code=422, detail="That does not look like an email address.")
    try:
        user = create_user(
            session,
            email=payload.email.strip(),
            full_name=payload.full_name.strip(),
            password=payload.password,
        )
        organization = create_organization(
            session,
            name=payload.organization.strip(),
            slug=_slug(payload.organization) + "-" + uuid.uuid4().hex[:6],
            owner=user,
        )
    except Exception as error:  # a short, readable refusal beats a stack trace
        session.rollback()
        raise HTTPException(status_code=400, detail=str(error)[:300]) from error
    session.commit()
    return {
        "email": user.email,
        "organization": organization.name,
        "message": "Account created. Sign in with your email and password.",
    }


def _slug(text: str) -> str:
    keep = [character if character.isalnum() else "-" for character in text.strip().lower()]
    slug = "".join(keep).strip("-")
    while "--" in slug:
        slug = slug.replace("--", "-")
    return slug or "organisation"
