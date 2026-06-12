from __future__ import annotations
from typing import Optional
from sqlmodel import SQLModel, Field

class Product(SQLModel, table=True):
    __tablename__ = "products"
    __table_args__ = {"extend_existing": True}
    
    productID: Optional[int] = Field(default=None, primary_key=True)
    productName: str = Field(...)
    supplierID: Optional[int] = Field(default=None)
    categoryID: Optional[int] = Field(default=None)
    quantityPerUnit: Optional[str] = Field(default=None)
    unitPrice: Optional[float] = Field(default=None)
    unitsInStock: Optional[int] = Field(default=None)
    unitsOnOrder: Optional[int] = Field(default=None)
    reorderLevel: Optional[int] = Field(default=None)
    discontinued: Optional[int] = Field(default=None)
