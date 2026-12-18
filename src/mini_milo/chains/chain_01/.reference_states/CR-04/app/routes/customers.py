import sqlite3

from fastapi import APIRouter, Depends, status

from app.db import get_db
from app.schemas import CustomerCreate, CustomerOut
from app import repositories

router = APIRouter(prefix="/customers", tags=["customers"])


@router.post("", response_model=CustomerOut, status_code=status.HTTP_201_CREATED)
def create_customer(
    payload: CustomerCreate, db: sqlite3.Connection = Depends(get_db)
) -> dict:
    return repositories.create_customer(db, email=payload.email, name=payload.name)


@router.get("/{customer_id}", response_model=CustomerOut)
def get_customer(customer_id: int, db: sqlite3.Connection = Depends(get_db)) -> dict:
    customer = repositories.get_customer(db, customer_id)
    if customer is None:
        from app.repositories import NotFoundError
        raise NotFoundError(f"Customer {customer_id} not found")
    return customer
