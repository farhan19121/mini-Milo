from datetime import datetime
from pydantic import BaseModel, Field, field_validator


def normalize_code(value: str) -> str:
    """Discount codes are matched case-insensitively: trim whitespace, uppercase."""
    return value.strip().upper()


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
    code: str | None = None

    @field_validator("code")
    @classmethod
    def _normalize_code(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = normalize_code(value)
        if not value:
            raise ValueError("code must not be blank")
        return value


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
    discount_code: str | None = None
    points_earned: int = 0
    items: list[OrderItemOut]


class DiscountCodeCreate(BaseModel):
    code: str
    percent_off: int = Field(ge=1, le=100)
    expires_at: datetime | None = None
    max_uses: int | None = Field(default=None, ge=1)
    min_order_cents: int | None = Field(default=None, ge=0)

    @field_validator("expires_at")
    @classmethod
    def _require_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.utcoffset() is None:
            raise ValueError("expires_at must include a timezone offset")
        return value

    @field_validator("code")
    @classmethod
    def _normalize_code(cls, value: str) -> str:
        value = normalize_code(value)
        if not value:
            raise ValueError("code must not be blank")
        return value


class DiscountCodeOut(BaseModel):
    id: int
    code: str
    percent_off: int
    expires_at: datetime | None = None
    max_uses: int | None = None
    min_order_cents: int | None = None
    times_used: int = 0
