from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.db import init_db
from app.repositories import ConflictError, NotFoundError
from app.routes import customers, discount_codes, orders, products


def create_app(db_path: str | None = None) -> FastAPI:
    """Create and configure a TinyShop FastAPI application backed by SQLite."""
    app = FastAPI(title="TinyShop", version="0.1.0")
    if db_path is not None:
        app.state.db_path = db_path
        app.state.db_initialized = True
        init_db(db_path)
    else:
        app.state.db_path = "tinyshop.db"
        app.state.db_initialized = False

    @app.exception_handler(NotFoundError)
    def handle_not_found(_request: Request, exc: NotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(ConflictError)
    def handle_conflict(_request: Request, exc: ConflictError) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    app.include_router(products.router)
    app.include_router(customers.router)
    app.include_router(orders.router)
    app.include_router(discount_codes.router)
    return app


app = create_app()
