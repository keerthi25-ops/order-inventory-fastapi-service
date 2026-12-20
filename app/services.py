from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.models import Order, Product
from app.repositories import OrderRepository, ProductRepository
from app.schemas import OrderCreate, ProductCreate


class DomainError(Exception):
    """Base exception for business-rule violations."""


class ResourceNotFoundError(DomainError):
    pass


class DuplicateResourceError(DomainError):
    pass


class InsufficientStockError(DomainError):
    pass


class ConcurrencyConflictError(DomainError):
    pass


class InvalidOrderStateError(DomainError):
    pass


class OrderInventoryService:
    """Service layer enforcing ACID transactions, idempotency, and optimistic locking."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.products = ProductRepository(db)
        self.orders = OrderRepository(db)

    def create_product(self, payload: ProductCreate) -> Product:
        if self.products.get_by_sku(payload.sku):
            raise DuplicateResourceError(f"Product with SKU '{payload.sku}' already exists.")
        try:
            product = self.products.create(
                sku=payload.sku,
                name=payload.name,
                unit_price=payload.unit_price,
                stock=payload.stock,
            )
            self.db.commit()
            self.db.refresh(product)
            return product
        except IntegrityError as exc:
            self.db.rollback()
            raise DuplicateResourceError(f"Product with SKU '{payload.sku}' already exists.") from exc
        except Exception:
            self.db.rollback()
            raise

    def get_product(self, sku: str) -> Product:
        product = self.products.get_by_sku(sku)
        if not product:
            raise ResourceNotFoundError(f"Product '{sku}' not found.")
        return product

    def place_order(self, payload: OrderCreate, idempotency_key: str) -> Order:
        # 1. Idempotency check: safe retry returns existing order without double-deducting stock
        existing = self.orders.get_by_idempotency_key(idempotency_key)
        if existing:
            return existing

        try:
            product = self.products.get_by_sku(payload.sku)
            if not product:
                raise ResourceNotFoundError(f"Product '{payload.sku}' not found.")

            if product.stock < payload.quantity:
                raise InsufficientStockError(
                    f"Requested {payload.quantity} units of '{payload.sku}', only {product.stock} available."
                )

            # 2. Optimistic-lock conditional stock deduction
            updated = self.products.deduct_stock_optimistic(
                product_id=product.id,
                expected_version=product.version,
                quantity=payload.quantity,
            )
            if not updated:
                raise ConcurrencyConflictError(
                    f"Concurrent inventory update detected for SKU '{payload.sku}'. Please retry."
                )

            # 3. Create order inside the same atomic transaction
            total_amount = round(product.unit_price * payload.quantity, 2)
            order = self.orders.create(
                idempotency_key=idempotency_key,
                product_id=product.id,
                quantity=payload.quantity,
                total_amount=total_amount,
            )
            self.db.commit()
            self.db.refresh(order)
            return order
        except IntegrityError:
            # Handle race condition when two identical Idempotency-Key requests arrive simultaneously
            self.db.rollback()
            existing = self.orders.get_by_idempotency_key(idempotency_key)
            if existing:
                return existing
            raise
        except Exception:
            self.db.rollback()
            raise

    def get_order(self, order_id: int) -> Order:
        order = self.orders.get_by_id(order_id)
        if not order:
            raise ResourceNotFoundError(f"Order #{order_id} not found.")
        return order

    def cancel_order(self, order_id: int) -> Order:
        try:
            order = self.orders.get_by_id(order_id)
            if not order:
                raise ResourceNotFoundError(f"Order #{order_id} not found.")
            if order.status == "CANCELLED":
                raise InvalidOrderStateError(f"Order #{order_id} is already cancelled.")

            order.status = "CANCELLED"
            self.products.restore_stock(order.product_id, order.quantity)
            self.db.commit()
            self.db.refresh(order)
            return order
        except Exception:
            self.db.rollback()
            raise