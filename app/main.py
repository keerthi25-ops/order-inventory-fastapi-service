from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, Header, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.database import Base, engine, get_db
from app.schemas import OrderCreate, OrderResponse, ProductCreate, ProductResponse
from app.services import (
    ConcurrencyConflictError,
    DuplicateResourceError,
    InsufficientStockError,
    InvalidOrderStateError,
    OrderInventoryService,
    ResourceNotFoundError,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="Order & Inventory Reservation Service",
    description="FastAPI microservice with Repository/Service patterns, ACID transactions, optimistic locking, and idempotent order creation.",
    version="1.0.0",
    lifespan=lifespan,
)


def get_service(db: Session = Depends(get_db)) -> OrderInventoryService:
    return OrderInventoryService(db)


@app.exception_handler(ResourceNotFoundError)
async def not_found_handler(_request: Request, exc: ResourceNotFoundError):
    return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content={"detail": str(exc)})


@app.exception_handler(DuplicateResourceError)
async def duplicate_handler(_request: Request, exc: DuplicateResourceError):
    return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={"detail": str(exc)})


@app.exception_handler(InsufficientStockError)
async def stock_handler(_request: Request, exc: InsufficientStockError):
    return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={"detail": str(exc)})


@app.exception_handler(ConcurrencyConflictError)
async def concurrency_handler(_request: Request, exc: ConcurrencyConflictError):
    return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={"detail": str(exc)})


@app.exception_handler(InvalidOrderStateError)
async def invalid_state_handler(_request: Request, exc: InvalidOrderStateError):
    return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={"detail": str(exc)})


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.post("/products", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
def create_product(payload: ProductCreate, service: OrderInventoryService = Depends(get_service)):
    return service.create_product(payload)


@app.get("/products/{sku}", response_model=ProductResponse)
def get_product(sku: str, service: OrderInventoryService = Depends(get_service)):
    return service.get_product(sku)


@app.post("/orders", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
def place_order(
    payload: OrderCreate,
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=4),
    service: OrderInventoryService = Depends(get_service),
):
    return service.place_order(payload, idempotency_key=idempotency_key)


@app.get("/orders/{order_id}", response_model=OrderResponse)
def get_order(order_id: int, service: OrderInventoryService = Depends(get_service)):
    return service.get_order(order_id)


@app.post("/orders/{order_id}/cancel", response_model=OrderResponse)
def cancel_order(order_id: int, service: OrderInventoryService = Depends(get_service)):
    return service.cancel_order(order_id)