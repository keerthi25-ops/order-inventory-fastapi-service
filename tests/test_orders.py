import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.repositories import ProductRepository


@pytest.fixture()
def client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def test_place_order_deducts_stock_and_bumps_version(client):
    res = client.post(
        "/products",
        json={"sku": "SKU-100", "name": "Thermal Printer", "unit_price": 1500.0, "stock": 10},
    )
    assert res.status_code == 201

    order_res = client.post(
        "/orders",
        headers={"Idempotency-Key": "order-key-001"},
        json={"sku": "SKU-100", "quantity": 3},
    )
    assert order_res.status_code == 201
    order = order_res.json()
    assert order["total_amount"] == 4500.0
    assert order["status"] == "CONFIRMED"

    prod = client.get("/products/SKU-100").json()
    assert prod["stock"] == 7
    assert prod["version"] == 2


def test_idempotent_retry_does_not_double_deduct(client):
    client.post(
        "/products",
        json={"sku": "SKU-200", "name": "Barcode Scanner", "unit_price": 500.0, "stock": 5},
    )
    first = client.post(
        "/orders",
        headers={"Idempotency-Key": "retry-key-999"},
        json={"sku": "SKU-200", "quantity": 2},
    )
    second = client.post(
        "/orders",
        headers={"Idempotency-Key": "retry-key-999"},
        json={"sku": "SKU-200", "quantity": 2},
    )
    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["id"] == second.json()["id"]
    assert client.get("/products/SKU-200").json()["stock"] == 3


def test_insufficient_stock_rolls_back_with_409(client):
    client.post(
        "/products",
        json={"sku": "SKU-300", "name": "POS Terminal", "unit_price": 8000.0, "stock": 2},
    )
    res = client.post(
        "/orders",
        headers={"Idempotency-Key": "over-order-001"},
        json={"sku": "SKU-300", "quantity": 5},
    )
    assert res.status_code == 409
    assert client.get("/products/SKU-300").json()["stock"] == 2


def test_cancel_order_restores_inventory_once(client):
    client.post(
        "/products",
        json={"sku": "SKU-400", "name": "Label Roll", "unit_price": 200.0, "stock": 10},
    )
    order_id = client.post(
        "/orders",
        headers={"Idempotency-Key": "cancel-key-001"},
        json={"sku": "SKU-400", "quantity": 4},
    ).json()["id"]

    cancel_res = client.post(f"/orders/{order_id}/cancel")
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "CANCELLED"
    assert client.get("/products/SKU-400").json()["stock"] == 10

    second_cancel = client.post(f"/orders/{order_id}/cancel")
    assert second_cancel.status_code == 409
    assert client.get("/products/SKU-400").json()["stock"] == 10


def test_optimistic_lock_conflict_returns_409(client, monkeypatch):
    client.post(
        "/products",
        json={"sku": "SKU-500", "name": "RFID Reader", "unit_price": 3000.0, "stock": 5},
    )
    monkeypatch.setattr(ProductRepository, "deduct_stock_optimistic", lambda *args, **kwargs: False)

    res = client.post(
        "/orders",
        headers={"Idempotency-Key": "race-key-001"},
        json={"sku": "SKU-500", "quantity": 1},
    )
    assert res.status_code == 409
    assert "Concurrent inventory update" in res.json()["detail"]
    assert client.get("/products/SKU-500").json()["stock"] == 5


def test_pydantic_rejects_invalid_quantity(client):
    res = client.post(
        "/orders",
        headers={"Idempotency-Key": "bad-qty-001"},
        json={"sku": "SKU-400", "quantity": 0},
    )
    assert res.status_code == 422