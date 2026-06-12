from contextlib import asynccontextmanager
from typing import List
from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select, update
from app.db import cache
from app.cache import RemoteUnavailable
from app.models import Product

@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Starting up: syncing remote -> local...")
    result = cache.sync(Product)
    count = result["Product"]
    print(f"Startup sync complete: {count} products in local cache.")
    yield
    print("Shutting down...")

app = FastAPI(title="Mirrored DB Cache Demo", lifespan=lifespan)

class ProductCreate(BaseModel):
    productName: str
    supplierID: int | None = None
    categoryID: int | None = None
    quantityPerUnit: str | None = None
    unitPrice: float | None = None
    unitsInStock: int | None = None
    unitsOnOrder: int | None = None
    reorderLevel: int | None = None
    discontinued: int | None = None

class ProductUpdate(BaseModel):
    productName: str | None = None
    supplierID: int | None = None
    categoryID: int | None = None
    quantityPerUnit: str | None = None
    unitPrice: float | None = None
    unitsInStock: int | None = None
    unitsOnOrder: int | None = None
    reorderLevel: int | None = None
    discontinued: int | None = None

@app.get("/products", response_model=List[Product])
def list_products():
    return cache.select_all(select(Product))

@app.get("/products/{product_id}", response_model=Product)
def get_product(product_id: int):
    product = cache.get(Product, product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return product

@app.post("/products", response_model=Product, status_code=status.HTTP_201_CREATED)
def add_product(data: ProductCreate):
    try:
        return cache.add(Product(**data.model_dump()))
    except RemoteUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e))

@app.put("/products/{product_id}", response_model=Product)
def modify_product(product_id: int, data: ProductUpdate):
    try:
        update_data = data.model_dump(exclude_unset=True)
        cache.execute(
            update(Product)
            .where(Product.productID == product_id)
            .values(**update_data)
        )
        updated = cache.get(Product, product_id)
        if not updated:
            raise HTTPException(status_code=404, detail="Product not found")
        return updated
    except RemoteUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e))

@app.delete("/products/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(product_id: int):
    try:
        product = cache.get(Product, product_id)
        if not product:
            raise HTTPException(status_code=404, detail="Product not found")
        cache.delete(product)
    except RemoteUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e))

@app.get("/cache/status")
def cache_status():
    return cache.status(Product)

@app.post("/cache/resync")
def resync_cache():
    result = cache.sync(Product)
    count = result["Product"]
    return {"message": f"Resynced {count} products from remote to local"}

@app.post("/admin/remote-down")
def toggle_remote_down(down: bool = True):
    cache.set_remote_down(down)
    return {"remote_down": down}
