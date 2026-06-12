import csv
import httpx
from sqlmodel import Session, select
from app.db import remote_engine, create_tables_remote
from app.models import Product

CSV_URL = "https://raw.githubusercontent.com/neo4j-contrib/northwind-neo4j/master/data/products.csv"

def seed_remote():
    create_tables_remote()
    
    response = httpx.get(CSV_URL, timeout=30.0)
    response.raise_for_status()
    
    lines = response.text.strip().split("\n")
    reader = csv.DictReader(lines)
    
    with Session(remote_engine) as session:
        existing_count = len(session.exec(select(Product)).all())
        if existing_count > 0:
            print(f"Remote already has {existing_count} products. Skipping seed.")
            return
        
        products = []
        for row in reader:
            product = Product(
                productName=row["productName"],
                supplierID=int(row["supplierID"]) if row.get("supplierID") else None,
                categoryID=int(row["categoryID"]) if row.get("categoryID") else None,
                quantityPerUnit=row.get("quantityPerUnit"),
                unitPrice=float(row["unitPrice"]) if row.get("unitPrice") else None,
                unitsInStock=int(row["unitsInStock"]) if row.get("unitsInStock") else None,
                unitsOnOrder=int(row["unitsOnOrder"]) if row.get("unitsOnOrder") else None,
                reorderLevel=int(row["reorderLevel"]) if row.get("reorderLevel") else None,
                discontinued=int(row["discontinued"]) if row.get("discontinued") else None,
            )
            products.append(product)
        
        session.add_all(products)
        session.commit()
        print(f"Seeded {len(products)} products into remote Postgres.")

if __name__ == "__main__":
    seed_remote()
