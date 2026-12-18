import sqlite3

from fastapi import APIRouter, Depends, status

from app import repositories
from app.db import get_db
from app.schemas import ProductCreate, ProductOut

router = APIRouter(prefix="/products", tags=["products"])


@router.post("", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def create_product(
    payload: ProductCreate, db: sqlite3.Connection = Depends(get_db)
) -> dict:
    return repositories.create_product(
        db,
        name=payload.name,
        price_cents=payload.price_cents,
        stock=payload.stock,
        active=payload.active,
        category=payload.category,
    )


@router.get("", response_model=list[ProductOut])
def list_products(db: sqlite3.Connection = Depends(get_db)) -> list[dict]:
    return repositories.list_products(db)
