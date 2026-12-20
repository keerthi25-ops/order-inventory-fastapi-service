from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class ProductCreate(BaseModel):
    sku: str = Field(..., min_length=2, max_length=64, examples=["SKU-1001"])
    name: str = Field(..., min_length=2, max_length=120, examples=["Wireless Barcode Scanner"])
    unit_price: float = Field(..., gt=0, examples=[2499.0])
    stock: int = Field(..., ge=0, examples=[50])


class ProductResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sku: str
    name: str
    unit_price: float
    stock: int
    version: int
    created_at: datetime


class OrderCreate(BaseModel):
    sku: str = Field(..., min_length=2, max_length=64, examples=["SKU-1001"])
    quantity: int = Field(..., gt=0, le=1000, examples=[2])


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    idempotency_key: str
    product_id: int
    quantity: int
    total_amount: float
    status: str
    created_at: datetime