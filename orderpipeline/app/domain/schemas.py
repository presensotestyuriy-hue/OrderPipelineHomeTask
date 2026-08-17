from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel, Field


class OrderItemIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    quantity: int = Field(gt=0, le=50)
    unit_price: Decimal = Field(ge=0)


class OrderCreateRequest(BaseModel):
    client_order_id: str | None = Field(default=None, max_length=200)
    customer_name: str = Field(min_length=1, max_length=200)
    restaurant_id: str | None = Field(default=None, max_length=100)
    items: list[OrderItemIn] = Field(min_length=1, max_length=50)
