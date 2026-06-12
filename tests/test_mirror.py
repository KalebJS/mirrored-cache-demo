import pytest
from sqlalchemy import select, update, delete
from sqlmodel import Session
from app.db import cache, remote_engine, local_engine, create_tables_remote, create_tables_local
from app.models import Product
from app.cache import RemoteUnavailable

@pytest.fixture(scope="function", autouse=True)
def setup_teardown():
    create_tables_remote()
    create_tables_local()
    
    with Session(remote_engine) as session:
        session.exec(delete(Product))
        session.commit()
    
    with Session(local_engine) as session:
        session.exec(delete(Product))
        session.commit()
    
    cache.set_remote_down(False)
    
    yield
    
    with Session(remote_engine) as session:
        session.exec(delete(Product))
        session.commit()
    
    with Session(local_engine) as session:
        session.exec(delete(Product))
        session.commit()

def test_sync_copies_remote_to_local():
    with Session(remote_engine) as session:
        session.add(Product(productName="Test Product A"))
        session.add(Product(productName="Test Product B"))
        session.commit()
    
    result = cache.sync(Product)
    assert result["Product"] == 2
    
    local_products = cache.select_all(select(Product))
    assert len(local_products) == 2
    assert local_products[0].productName in ["Test Product A", "Test Product B"]

def test_select_methods():
    with Session(local_engine) as session:
        session.add(Product(productName="Local Product 1", unitPrice=10.0))
        session.add(Product(productName="Local Product 2", unitPrice=20.0))
        session.commit()
    
    all_products = cache.select_all(select(Product))
    assert len(all_products) == 2
    
    one_product = cache.select_one_or_none(select(Product).where(Product.unitPrice == 10.0))
    assert one_product is not None
    assert one_product.productName == "Local Product 1"
    
    no_product = cache.select_one_or_none(select(Product).where(Product.unitPrice == 999.0))
    assert no_product is None

def test_get_by_primary_key():
    with Session(local_engine) as session:
        p = Product(productName="Local Only Product")
        session.add(p)
        session.commit()
        session.refresh(p)
        pk = p.productID
    
    product = cache.get(Product, pk)
    assert product is not None
    assert product.productName == "Local Only Product"

def test_add_writes_to_both_databases():
    product = Product(productName="New Product", unitPrice=25.50, unitsInStock=100)
    
    created = cache.add(product)
    assert created.productName == "New Product"
    assert created.productID is not None
    
    with Session(remote_engine) as session:
        remote_product = session.get(Product, created.productID)
        assert remote_product is not None
        assert remote_product.productName == "New Product"
    
    with Session(local_engine) as session:
        local_product = session.get(Product, created.productID)
        assert local_product is not None
        assert local_product.productName == "New Product"

def test_add_all_writes_to_both():
    products = [
        Product(productName="Bulk 1", unitPrice=10.0),
        Product(productName="Bulk 2", unitPrice=20.0),
    ]
    
    created = cache.add_all(products)
    assert len(created) == 2
    assert all(p.productID is not None for p in created)
    
    with Session(remote_engine) as session:
        remote_products = session.exec(select(Product)).all()
        assert len(remote_products) == 2
    
    with Session(local_engine) as session:
        local_products = session.exec(select(Product)).all()
        assert len(local_products) == 2

def test_delete_removes_from_both():
    product = Product(productName="To Delete", unitPrice=50.0)
    created = cache.add(product)
    
    cache.delete(created)
    
    with Session(remote_engine) as session:
        remote_product = session.get(Product, created.productID)
        assert remote_product is None
    
    with Session(local_engine) as session:
        local_product = session.get(Product, created.productID)
        assert local_product is None

def test_execute_select_reads_local():
    with Session(local_engine) as session:
        session.add(Product(productName="Local Test"))
        session.commit()
    
    results = cache.execute(select(Product))
    assert len(results) == 1
    assert results[0].productName == "Local Test"

def test_execute_update_writes_both():
    product = Product(productName="Original", unitPrice=10.0)
    created = cache.add(product)
    
    cache.execute(
        update(Product)
        .where(Product.productID == created.productID)
        .values(unitPrice=99.0)
    )
    
    with Session(remote_engine) as session:
        remote_product = session.get(Product, created.productID)
        assert remote_product.unitPrice == 99.0
    
    with Session(local_engine) as session:
        local_product = session.get(Product, created.productID)
        assert local_product.unitPrice == 99.0

def test_remote_failure_prevents_local_write():
    with Session(local_engine) as session:
        session.add(Product(productName="Existing"))
        session.commit()
    
    cache.set_remote_down(True)
    
    with pytest.raises(RemoteUnavailable):
        cache.add(Product(productName="Should Fail"))
    
    with Session(local_engine) as session:
        local_products = session.exec(select(Product)).scalars().all()
        assert len(local_products) == 1
        assert local_products[0].productName == "Existing"

def test_status_shows_sync_state():
    with Session(remote_engine) as session:
        session.add(Product(productName="Remote 1"))
        session.add(Product(productName="Remote 2"))
        session.commit()
    
    with Session(local_engine) as session:
        session.add(Product(productName="Local 1"))
        session.commit()
    
    status = cache.status(Product)
    assert status["remote_count"] == 2
    assert status["local_count"] == 1
    assert status["in_sync"] is False
    
    cache.sync(Product)
    status = cache.status(Product)
    assert status["in_sync"] is True
