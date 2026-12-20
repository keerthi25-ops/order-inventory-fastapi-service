from sqlalchemy import select, update
from sqlalchemy.orm import Session
from app.models import Order, Product


class ProductRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_sku(self, sku: str) -> Product | None:
        return self.db.scalar(select(Product).where(Product.sku == sku))

    def get_by_id(self, product_id: int) -> Product | None:
        return self.db.scalar(select(Product).where(Product.id == product_id))

    def create(self, sku: str, name: str, unit_price: float, stock: int) -> Product:
        product = Product(sku=sku, name=name, unit_price=unit_price, stock=stock, version=1)
        self.db.add(product)
        self.db.flush()
        return product

    def deduct_stock_optimistic(self, product_id: int, expected_version: int, quantity: int) -> bool:
        """Atomically deduct stock only if version matches and sufficient stock exists."""
        stmt = (
            update(Product)
            .where(
                Product.id == product_id,
                Product.version == expected_version,
                Product.stock >= quantity,
            )
            .values(
                stock=Product.stock - quantity,
                version=Product.version + 1,
            )
        )
        result = self.db.execute(stmt)
        return result.rowcount == 1

    def restore_stock(self, product_id: int, quantity: int) -> None:
        stmt = (
            update(Product)
            .where(Product.id == product_id)
            .values(
                stock=Product.stock + quantity,
                version=Product.version + 1,
            )
        )
        self.db.execute(stmt)


class OrderRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, order_id: int) -> Order | None:
        return self.db.scalar(select(Order).where(Order.id == order_id))

    def get_by_idempotency_key(self, idempotency_key: str) -> Order | None:
        return self.db.scalar(select(Order).where(Order.idempotency_key == idempotency_key))

    def create(self, idempotency_key: str, product_id: int, quantity: int, total_amount: float) -> Order:
        order = Order(
            idempotency_key=idempotency_key,
            product_id=product_id,
            quantity=quantity,
            total_amount=total_amount,
            status="CONFIRMED",
        )
        self.db.add(order)
        self.db.flush()
        return order