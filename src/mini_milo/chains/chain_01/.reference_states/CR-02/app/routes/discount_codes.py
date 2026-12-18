from datetime import timezone
import sqlite3

from fastapi import APIRouter, Depends, status

from app import repositories
from app.db import get_db
from app.repositories import NotFoundError
from app.schemas import DiscountCodeCreate, DiscountCodeOut, normalize_code

router = APIRouter(prefix="/discount-codes", tags=["discount-codes"])


@router.post("", response_model=DiscountCodeOut, status_code=status.HTTP_201_CREATED)
def create_discount_code(
    payload: DiscountCodeCreate, db: sqlite3.Connection = Depends(get_db)
) -> dict:
    expires_at = (
        payload.expires_at.astimezone(timezone.utc).isoformat()
        if payload.expires_at is not None
        else None
    )
    return repositories.create_discount_code(
        db,
        code=payload.code,
        percent_off=payload.percent_off,
        expires_at=expires_at,
        max_uses=payload.max_uses,
        min_order_cents=payload.min_order_cents,
    )


@router.get("/{code}", response_model=DiscountCodeOut)
def get_discount_code(code: str, db: sqlite3.Connection = Depends(get_db)) -> dict:
    found = repositories.get_discount_code(db, normalize_code(code))
    if found is None:
        raise NotFoundError(f"Discount code '{code}' not found")
    return found
