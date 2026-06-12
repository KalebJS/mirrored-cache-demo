# Mirrored DB Cache Demo

> ⚠️ **DEMO/POC ONLY** - This is a proof-of-concept demonstration project, not production-ready code. It showcases the mirrored cache pattern for educational purposes.

A FastAPI application demonstrating a mirrored database cache pattern using SQLModel and a generic `MirroredCache` class. This demo uses Postgres (Docker) as the "production/remote" database and SQLite as the local mirror cache.

## What This Demonstrates

- **Remote-first writes**: Ensures the local cache never contains data that doesn't exist in the remote database
- **Local-only reads**: Fast queries against the cache without hitting the remote database
- **Generic implementation**: Model-agnostic `MirroredCache` class with a SQLModel Session-like API
- **Failure handling**: Demonstrates what happens when remote writes fail (local remains unchanged)

## Architecture

- **Remote DB**: Postgres 16 in Docker (simulates Snowflake/production)
- **Local Cache**: SQLite via SQLModel
- **MirroredCache**: Model-agnostic class with SQLModel Session-like API
- **Read Strategy**: All reads query local cache only
- **Write Strategy**: Writes go to remote first, then local (ensures data integrity)
- **Startup Sync**: On app startup, all remote data is copied to local cache

### MirroredCache API

The `MirroredCache` class provides a Session-like interface:

**Reads (local cache only)**:
- `select_one(statement)` - Execute SELECT, return exactly one result
- `select_one_or_none(statement)` - Return one result or None
- `select_all(statement)` - Return all results
- `get(model, pk)` - Get by primary key

**Writes (remote-first, then local)**:
- `add(instance)` - Insert single instance
- `add_all(instances)` - Batch insert
- `delete(instance)` - Delete by primary key
- `execute(statement)` - Read/write-aware: SELECTs run on local, UPDATE/DELETE/INSERT run on both

**Management**:
- `sync(*models)` - Copy all rows from remote to local
- `status(*models)` - Get remote/local counts and sync state
- `set_remote_down(bool)` - Toggle failure simulation

## Setup

### 1. Start Postgres

```bash
docker-compose up -d
```

### 2. Create Virtual Environment

```bash
python3 -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Seed Remote Database

Downloads Northwind products dataset (77 rows) and populates Postgres:

```bash
python -m app.seed
```

### 5. Start FastAPI App

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8001
```

The app will automatically sync all remote data to local cache on startup.

## API Endpoints

### Read Operations (Local Cache Only)

```bash
# List all products
curl http://localhost:8001/products

# Get specific product
curl http://localhost:8001/products/1
```

### Write Operations (Remote-First, Then Local)

```bash
# Create product
curl -X POST http://localhost:8001/products \
  -H "Content-Type: application/json" \
  -d '{"productName": "New Product", "unitPrice": 99.99, "unitsInStock": 50}'

# Update product (uses cache.execute with UPDATE statement)
curl -X PUT http://localhost:8001/products/1 \
  -H "Content-Type: application/json" \
  -d '{"unitPrice": 29.99}'

# Delete product
curl -X DELETE http://localhost:8001/products/1
```

### Cache Management

```bash
# Check cache status (compare remote vs local counts)
curl http://localhost:8001/cache/status

# Re-sync cache from remote
curl -X POST http://localhost:8001/cache/resync
```

### Demo: Remote Failure Scenario

```bash
# Enable simulated remote failure
curl -X POST "http://localhost:8001/admin/remote-down?down=true"

# Try to write (will return 503, local cache remains unchanged)
curl -X POST http://localhost:8001/products \
  -H "Content-Type: application/json" \
  -d '{"productName": "Should Fail", "unitPrice": 25.00}'

# Verify local cache unchanged
curl http://localhost:8001/cache/status

# Disable remote failure
curl -X POST "http://localhost:8001/admin/remote-down?down=false"
```

## Running Tests

```bash
pytest tests/ -v
```

Tests verify:
- Remote-to-local sync
- Reads from local cache
- Writes to both databases
- Remote failure prevents local write (integrity guarantee)
- Updates propagate to both databases

## Project Structure

```
mirrored-cache-demo/
├── docker-compose.yml       # Postgres service
├── requirements.txt         # Python dependencies
├── app/
│   ├── config.py           # DB connection settings
│   ├── models.py           # Product SQLModel
│   ├── db.py              # Engines + cache singleton
│   ├── cache.py           # MirroredCache class
│   ├── seed.py            # CSV download and remote seeding
│   └── main.py            # FastAPI app and endpoints
└── tests/
    └── test_mirror.py     # Pytest test suite
```

## Using MirroredCache in Your Code

```python
from sqlalchemy import select, update
from app.db import cache
from app.models import Product

# Startup sync
cache.sync(Product)

# Read operations (local only)
products = cache.select_all(select(Product))
product = cache.get(Product, 1)
one = cache.select_one_or_none(select(Product).where(Product.unitPrice > 100))

# Write operations (remote-first, then local)
new_product = cache.add(Product(productName="Test", unitPrice=99.99))
cache.add_all([Product(...), Product(...)])

# Updates via execute (write-aware)
cache.execute(
    update(Product)
    .where(Product.productID == 1)
    .values(unitPrice=29.99)
)

# Delete
product = cache.get(Product, 1)
cache.delete(product)

# Cache management
status = cache.status(Product)  # {"remote_count": 77, "local_count": 77, "in_sync": true}
cache.set_remote_down(True)  # Simulate remote failure
```

## Key Behaviors

1. **Startup**: App connects to remote Postgres, creates local SQLite schema, and bulk-copies all rows
2. **Reads**: Fast queries against local SQLite cache only
3. **Writes**: 
   - Write to remote Postgres first
   - Only if successful, write to local SQLite
   - If remote fails, return 503 and leave local unchanged
4. **Data Integrity**: Local cache never contains data that isn't in remote

## Cleanup

```bash
# Stop and remove containers
docker-compose down -v

# Remove local cache
rm cache.db
```
