"""The application: ``uvicorn shop_api.main:app``."""

from __future__ import annotations

from fastapi import FastAPI
from sqlalchemy.orm import sessionmaker

from . import __version__
from .database import make_engine
from .errors import register_error_handlers
from .routers import categories, customers, orders, products, system

DESCRIPTION = """
A small web shop: categories, products, customers and orders.

* Lists are paginated: `page` and `per_page`.
* Prices are exact decimals, returned as strings such as `"89.95"`.
* Placing an order takes the items out of stock; cancelling puts them back.
"""


def create_app(database_url: str | None = None) -> FastAPI:
    """Application factory: every call builds an independent app.

    The tests use this to run against their own database.
    """
    app = FastAPI(title="Shop API", version=__version__, description=DESCRIPTION)

    engine = make_engine(database_url)
    app.state.engine = engine
    app.state.session_factory = sessionmaker(engine)

    for module in (system, categories, products, customers, orders):
        app.include_router(module.router)
    register_error_handlers(app)

    # The tables are NOT created here: several workers starting at the same
    # time would all try to create them. Run ``python -m shop_api.cli init-db``.
    return app


app = create_app()
