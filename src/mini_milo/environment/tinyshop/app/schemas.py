from datetime import datetime
from pydantic import BaseModel, Field


class ProductCreate(BaseModel):
    name: str = Field(min_length=1)
    price_cents: int = Field(ge=0)
    stock: int = Field(ge=0)
    active: bool = True
    category: str = Field(min_length=1)


class ProductOut(BaseModel):
    id: int
    name: str
    price_cents: int
    stock: int
    active: bool
    category: str


class CustomerCreate(BaseModel):
    email: str = Field(min_length=3)
    name: str = Field(min_length=1)


class CustomerOut(BaseModel):
    id: int
    email: str
    name: str
    loyalty_points: int


class OrderItemCreate(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(gt=0)


class OrderCreate(BaseModel):
    customer_id: int = Field(gt=0)
    items: list[OrderItemCreate] = Field(min_length=1)


class OrderItemOut(BaseModel):
    id: int
    order_id: int
    product_id: int
    quantity: int
    unit_price_cents: int


class OrderOut(BaseModel):
    id: int
    customer_id: int
    status: str
    subtotal_cents: int
    discount_cents: int
    total_cents: int
    created_at: datetime
    items: list[OrderItemOut]
