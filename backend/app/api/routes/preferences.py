"""Reading and writing the caller's own interface preferences."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import current_principal, get_db
from app.modules.identity.access import Principal
from app.modules.identity.preferences import PreferenceError, read, update

router = APIRouter(prefix="/me", tags=["preferences"])


class PreferencesBody(BaseModel):
    language: str = Field(default="en", max_length=8)
    timezone: str = Field(default="UTC", max_length=64)
    date_format: str = Field(default="YYYY-MM-DD", max_length=20)
    currency: str = Field(default="", max_length=8)


@router.get("/preferences", summary="The caller's interface preferences")
def get_preferences(
    principal: Principal = Depends(current_principal), session: Session = Depends(get_db)
) -> dict:
    return read(session, principal)


@router.put("/preferences", summary="Change the caller's interface preferences")
def put_preferences(
    payload: PreferencesBody,
    principal: Principal = Depends(current_principal),
    session: Session = Depends(get_db),
) -> dict:
    try:
        return update(session, principal, payload.model_dump())
    except PreferenceError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
