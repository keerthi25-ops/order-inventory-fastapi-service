# Order & Inventory Reservation Microservice (FastAPI)

A production-structured Python REST microservice built with **FastAPI**, **SQLAlchemy 2.0**, and **Pydantic v2** demonstrating clean architecture, ACID transaction management, optimistic concurrency control, and idempotent order creation.

## Architecture & Design Patterns
- **Layered Separation:** HTTP routes (`app/main.py`) → Business logic & transactions (`app/services.py`) → Database queries (`app/repositories.py`) → ORM models (`app/models.py`) → Pydantic schemas (`app/schemas.py`).
- **Dependency Injection:** FastAPI `Depends()` injects scoped database sessions and service instances cleanly, making unit tests fast and isolated.
- **ACID Transactions & Rollback:** Order creation atomically checks inventory, deducts stock, and inserts the order—rolling back cleanly on stock shortages, validation failures, or DB conflicts.
- **Optimistic Locking (`version` column):** Conditional `UPDATE ... WHERE id = ? AND version = ? AND stock >= ?` prevents race-condition overselling under concurrent traffic without blocking reads.
- **Idempotent Writes (`Idempotency-Key` header):** Safe client retries return the original confirmed order instead of deducting inventory twice.
- **Database Portability:** Runs zero-setup on SQLite locally and switches to PostgreSQL via the `DATABASE_URL` environment variable.

## API Endpoints
| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/health` | Service health check |
| `POST` | `/products` | Register a product SKU with initial stock |
| `GET` | `/products/{sku}` | Fetch current stock and optimistic-lock version |
| `POST` | `/orders` | Place an idempotent order (requires `Idempotency-Key` header) |
| `GET` | `/orders/{order_id}` | Retrieve order details |
| `POST` | `/orders/{order_id}/cancel` | Cancel an order and atomically restore stock |

## Quick Start & Tests
```bash
pip install -r requirements.txt
python -m pytest -v
uvicorn app.main:app --reload