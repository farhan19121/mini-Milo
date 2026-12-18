from datetime import datetime
import sqlite3

from fastapi import APIRouter, Depends, status

from app.clock import get_clock
from app.db import get_db
from app.schemas import OrderCreate, OrderOut
from app.services import orders as order_service

router = APIRouter(prefix="/orders", tags=["orders"])


@router.post("", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def create_order(
    payload: OrderCreate,
    db: sqlite3.Connection = Depends(get_db),
    now: datetime = Depends(get_clock),
) -> dict:
    return order_service.create_order(db, payload, now)


@router.get("/{order_id}", response_model=OrderOut)
def get_order(order_id: int, db: sqlite3.Connection = Depends(get_db)) -> dict:
    return order_service.get_order(db, order_id)
