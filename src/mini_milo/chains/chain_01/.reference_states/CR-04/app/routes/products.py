import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app import repositories
from app.db import get_db
from app.repositories import NotFoundError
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
def list_products(
    active: bool | None = None,
    category: str | None = None,
    min_price: int | None = Query(default=None, ge=0),
    max_price: int | None = Query(default=None, ge=0),
    db: sqlite3.Connection = Depends(get_db),
) -> list[dict]:
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(
            status_code=422, detail="min_price must not be greater than max_price"
        )
    return repositories.list_products(
        db,
        active=active,
        category=category,
        min_price=min_price,
        max_price=max_price,
    )


@router.get("/{product_id}", response_model=ProductOut)
def get_product(product_id: int, db: sqlite3.Connection = Depends(get_db)) -> dict:
    product = repositories.get_product(db, product_id)
    if product is None:
        raise NotFoundError(f"Product {product_id} not found")
    return product
