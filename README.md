# Python FastAPI PostgreSQL app

🇬🇧 English · [🇳🇱 Nederlands](README.nl.md)

A small web shop REST API built with **FastAPI**, **SQLAlchemy 2**, **Pydantic 2** and
**PostgreSQL**. It is the same shop as
[python-flask-postgres-api](https://github.com/substoiq/python-flask-postgres-api), with the
same endpoints and the same database, but written with FastAPI. Putting the two repositories
side by side shows what each framework does for you.

- Categories, products, customers and orders, plus statistics
- Interactive documentation at `/docs`, generated from the code
- Searching, filtering, sorting and pagination
- Orders take items out of stock inside one transaction, with row locks
- Rules enforced by PostgreSQL itself: unique names, foreign keys, check constraints
- Tests run against a real PostgreSQL; Docker Compose starts everything with one command

## Contents

- [Quick start with Docker](#quick-start-with-docker)
- [Running locally](#running-locally)
- [Interactive documentation](#interactive-documentation)
- [Endpoints](#endpoints)
- [Try it with curl](#try-it-with-curl)
- [Errors](#errors)
- [How FastAPI is used](#how-fastapi-is-used)
- [Flask and FastAPI side by side](#flask-and-fastapi-side-by-side)
- [What PostgreSQL adds](#what-postgresql-adds)
- [Project layout](#project-layout)
- [Tests](#tests)
- [Configuration](#configuration)
- [Ideas for next steps](#ideas-for-next-steps)

## Quick start with Docker

```bash
docker compose up --build -d
docker compose exec api python -m shop_api.cli seed    # optional: demo data
curl http://localhost:8000/products
```

Then open <http://localhost:8000/docs>.

This starts two containers: `db` (PostgreSQL 17) and `api` (the FastAPI app under uvicorn).
The API waits until the database accepts connections and creates its tables at start.
The data lives in the Docker volume `pgdata` and survives restarts. `docker compose down -v`
removes everything, including the data.

## Running locally

You need Python 3.11+ and [uv](https://docs.astral.sh/uv/). Only the database runs in Docker:

```bash
docker compose up -d db                      # PostgreSQL on localhost:5432
uv sync                                      # create .venv and install dependencies
uv run python -m shop_api.cli init-db        # create the tables
uv run python -m shop_api.cli seed           # optional: demo data
uv run uvicorn shop_api.main:app --reload    # http://localhost:8000
```

Without uv: `python -m venv .venv`, activate it, `pip install -r requirements.txt`, and leave
out `uv run` in the commands above.

Using your own PostgreSQL instead? Create a database and point `DATABASE_URL` at it, see
[Configuration](#configuration).

## Interactive documentation

FastAPI builds an OpenAPI description from the type hints and Pydantic models in the code and
serves it in three forms:

| URL             | What                                                              |
| --------------- | ----------------------------------------------------------------- |
| `/docs`         | Swagger UI: read the API and try every endpoint from the browser  |
| `/redoc`        | ReDoc: the same information as a reference page                   |
| `/openapi.json` | The raw OpenAPI document, for tools and code generators           |

Nothing in this documentation is written by hand, so it cannot drift away from the code.

## Endpoints

| Method                  | URL                              | What it does                                    |
| ----------------------- | -------------------------------- | ----------------------------------------------- |
| GET                     | `/`                              | Pointers to the documentation                   |
| GET                     | `/health`                        | 200 when the app and the database are reachable |
| GET                     | `/stats`                         | Counts, revenue, best sellers, low stock        |
| GET, POST               | `/categories`                    | List / create categories                        |
| GET, PUT, PATCH, DELETE | `/categories/{id}`               | One category                                    |
| GET                     | `/categories/{id}/products`      | Products in a category                          |
| GET, POST               | `/products`                      | List / create products                          |
| GET, PUT, PATCH, DELETE | `/products/{id}`                 | One product                                     |
| GET, POST               | `/customers`                     | List / create customers                         |
| GET, PUT, PATCH, DELETE | `/customers/{id}`                | One customer                                    |
| GET                     | `/customers/{id}/orders`         | Orders of a customer                            |
| GET, POST               | `/orders`                        | List orders / place an order                    |
| GET, PATCH              | `/orders/{id}`                   | One order / change its status                   |

`PUT` replaces a record (all required fields must be present), `PATCH` changes only the fields
you send.

### Lists

Every list is paginated and looks like this:

```json
{"items": [...], "page": 1, "per_page": 20, "total": 12, "pages": 1}
```

| Parameter                 | Where                               | Meaning                                            |
| ------------------------- | ----------------------------------- | -------------------------------------------------- |
| `page`, `per_page`        | all lists                           | Page number (from 1) and page size (1–100)         |
| `q`                       | categories, products, customers     | Case-insensitive search in the name (and email)    |
| `category_id`             | products                            | Only this category                                 |
| `min_price`, `max_price`  | products                            | Price range                                        |
| `in_stock`                | products                            | `true`: in stock, `false`: sold out                |
| `sort`                    | products                            | `id`, `name`, `price`, `qty`, `created_at`; prefix `-` for descending |
| `status`, `customer_id`   | orders                              | Filter orders                                      |
| `low_stock_threshold`     | stats                               | Stock level that counts as low (default 5)         |

An unknown parameter on a list is an error (422), so a typo never silently returns everything.

### Fields

| Resource | Fields you send                                                           |
| -------- | ------------------------------------------------------------------------- |
| Category | `name` (required, unique), `description`                                  |
| Product  | `name` (required, unique), `price` (required), `qty` (required), `description`, `category_id` |
| Customer | `name` (required), `email` (required, unique)                             |
| Order    | `customer_id`, `items`: a list of `{"product_id": ..., "quantity": ...}`  |

Prices are accepted as a number or a string with at most two decimals, and always returned as
a string such as `"89.95"`. Money is stored as `NUMERIC(10, 2)`; a JSON float cannot represent
every amount exactly.

### Orders

An order starts as `pending`. `PATCH /orders/{id}` with `{"status": "..."}` moves it on:

```text
pending ──> paid ──> shipped
   │          │
   └──────────┴────> cancelled
```

Placing an order lowers the stock; cancelling puts the items back. An order stores the price
of that moment, so changing a product's price later does not change old orders.

## Try it with curl

After `seed`:

```bash
API=http://localhost:8000

# Search, sort and paginate
curl "$API/products?q=pi&sort=-price&per_page=5"
curl "$API/products?category_id=2&in_stock=true"

# Create a category and a product in it
curl -X POST $API/categories -H 'Content-Type: application/json' \
     -d '{"name": "Tools", "description": "Soldering and more"}'
curl -X POST $API/products -H 'Content-Type: application/json' \
     -d '{"name": "Soldering iron", "price": 34.95, "qty": 8, "category_id": 5}'

# Change only the stock
curl -X PATCH $API/products/13 -H 'Content-Type: application/json' -d '{"qty": 20}'

# Place an order, pay it, look at the totals
curl -X POST $API/orders -H 'Content-Type: application/json' \
     -d '{"customer_id": 1, "items": [{"product_id": 1, "quantity": 2}, {"product_id": 5, "quantity": 1}]}'
curl -X PATCH $API/orders/1 -H 'Content-Type: application/json' -d '{"status": "paid"}'
curl $API/stats
```

The answer to the order:

```json
{
  "id": 1,
  "status": "pending",
  "customer": {"id": 1, "name": "Ada Lovelace"},
  "items": [
    {"product_id": 1, "product_name": "Raspberry Pi 5 8GB", "quantity": 2, "unit_price": "89.95", "line_total": "179.90"},
    {"product_id": 5, "product_name": "BME280", "quantity": 1, "unit_price": "7.95", "line_total": "7.95"}
  ],
  "total": "187.85",
  "created_at": "2026-11-16T19:57:00.621403Z"
}
```

## Errors

Errors use FastAPI's own shape, with everything under `detail`. For 404, 405 and 409 that is a
sentence:

```json
{"detail": "Not enough stock for: HC-SR04."}
```

For 422 it is a list with one entry per problem; `loc` says where the problem is:

```json
{"detail": [{"type": "greater_than_equal", "loc": ["body", "price"],
             "msg": "Input should be greater than or equal to 0", "input": -5, "ctx": {"ge": 0}}]}
```

| Code | When                                                                              |
| ---- | --------------------------------------------------------------------------------- |
| 404  | The record or URL does not exist                                                  |
| 405  | The method is not allowed on this URL                                             |
| 409  | Duplicate name or email, deleting something that is still in use, not enough stock, a status change that is not allowed |
| 422  | The body, query string or id failed validation, including a body that is not valid JSON |
| 503  | `/health` only: the database cannot be reached                                    |

For a 409 that comes from a database constraint, the sentence ends with PostgreSQL's own
explanation, for example `Key (email)=(ada@example.com) already exists.`

## How FastAPI is used

The parts worth reading in the code:

| Topic                  | Where                    | What happens                                                              |
| ---------------------- | ------------------------ | ------------------------------------------------------------------------- |
| Request bodies         | `schemas.py`             | A Pydantic model as parameter type: FastAPI parses, validates and documents it |
| Create / Update / Out  | `schemas.py`             | Three models per resource; `Update` has every field optional for PATCH    |
| Partial updates        | `routers/products.py`    | `model_dump(exclude_unset=True)` gives only the fields the client sent    |
| Responses              | `routers/*.py`           | `response_model=` turns SQLAlchemy objects into JSON and filters the fields |
| Query strings          | `schemas.py`, `routers/` | A Pydantic model with `Query()`: filters are validated like a body        |
| Generic pagination     | `schemas.py`             | `Page[ProductOut]`: one envelope model, reused for every list             |
| Dependency injection   | `database.py`            | `SessionDep` gives each request its own database session and closes it afterwards |
| Custom error handler   | `errors.py`              | PostgreSQL constraint violations become 409 answers                       |
| Application factory    | `main.py`                | `create_app()` lets the tests run against their own database              |

The endpoints are plain `def` functions, not `async def`. FastAPI runs those in a thread pool,
which fits the normal (blocking) SQLAlchemy session and keeps the code easy to follow.

## Flask and FastAPI side by side

The same shop in both repositories:

| Topic               | Flask version                                  | FastAPI version                               |
| ------------------- | ---------------------------------------------- | --------------------------------------------- |
| Validation          | marshmallow schemas, called by hand            | Pydantic models, applied through type hints   |
| Documentation       | The README                                     | Generated: `/docs`, `/redoc`, `/openapi.json` |
| Database session    | Flask-SQLAlchemy's `db.session`                | A dependency: `session: SessionDep`           |
| Error shape         | `{"error": {"code", "name", "message"}}`       | `{"detail": ...}`                             |
| Invalid JSON        | 400, wrong `Content-Type` 415                  | 422 for both                                  |
| Price `9.999`       | Rounded to `10.00`                             | Rejected (422)                                |
| An id that is too large | 404                                        | 422                                           |
| Server              | gunicorn (WSGI)                                | uvicorn (ASGI)                                |
| Commands            | `flask init-db`, `flask seed`                  | `python -m shop_api.cli init-db` / `seed`     |
| Models, SQL, tests  | The same                                       | The same                                      |

## What PostgreSQL adds

| Topic               | Where                         | What happens                                                                 |
| ------------------- | ----------------------------- | ---------------------------------------------------------------------------- |
| Driver              | `database.py`                 | psycopg 3; `postgres://` URLs are rewritten to `postgresql+psycopg://`       |
| Exact money         | `models.py`, `schemas.py`     | `NUMERIC(10, 2)` and Python `Decimal` instead of floats                      |
| Constraints         | `models.py`                   | Unique, foreign key and check constraints guard the data, whoever writes it  |
| Transactions        | `routers/orders.py`           | Order, order lines and stock change together or not at all                   |
| Row locks           | `routers/orders.py`           | `SELECT ... FOR UPDATE` stops two requests from selling the same last item   |
| Search              | `routers/products.py`         | `ILIKE`, PostgreSQL's case-insensitive `LIKE`                                |
| Aggregates          | `routers/system.py`           | `/stats` lets the database do the counting with `SUM` and `GROUP BY`         |
| Timestamps          | `models.py`                   | `timestamptz` columns filled in by the database (`now()`)                    |
| Creating tables     | `cli.py`, `Dockerfile`        | `init-db` runs once before the workers start, not in every worker            |

The row lock has its own test: eight threads order the same product while two are in stock.
Exactly two orders succeed. Without `FOR UPDATE` that test fails.

## Project layout

```text
shop_api/
├── main.py            application factory, the app
├── database.py        engine and the per-request session
├── models.py          tables: Category, Product, Customer, Order, OrderItem
├── schemas.py         Pydantic models for bodies, query strings and responses
├── errors.py          404 / 409 / 422 helpers, constraint violations as 409
├── pagination.py      paginate
├── cli.py             init-db, seed
└── routers/
    ├── system.py      /, /health, /stats
    ├── categories.py
    ├── products.py
    ├── customers.py
    └── orders.py
tests/                 pytest, against a real PostgreSQL
docker-compose.yml     PostgreSQL + API
Dockerfile
```

## Tests

The tests need a PostgreSQL database of their own, because they empty all tables before every
test. `docker compose up -d db` creates one named `shop_test`.

```bash
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

Another database: set `TEST_DATABASE_URL`. The tests never use `DATABASE_URL`, so they cannot
wipe your development data.

GitHub Actions runs the same checks on every push, with PostgreSQL as a service container, and
a second job builds the image and smoke-tests the Compose setup.

## Configuration

| Variable            | Default                                                    | Meaning                         |
| ------------------- | ---------------------------------------------------------- | ------------------------------- |
| `DATABASE_URL`      | `postgresql+psycopg://shop:shop@localhost:5432/shop`       | The database of the app         |
| `TEST_DATABASE_URL` | `postgresql+psycopg://shop:shop@localhost:5432/shop_test`  | The database of the tests       |

The `shop` / `shop` credentials in `docker-compose.yml` are for local development. Use your own
password, from an environment variable or a secret, for anything reachable from outside.

## Ideas for next steps

- Migrations with Alembic, so the schema can change while keeping the data
- Authentication with FastAPI's security helpers, for example API keys or OAuth2 with JWT
- `async def` endpoints with SQLAlchemy's async session
- Full-text search with PostgreSQL's `tsvector` instead of `ILIKE`
- A `JSONB` column for free-form product attributes

## Dependency updates

[Dependabot](.github/dependabot.yml) checks once a month for newer versions of the Python packages, the GitHub Actions, the Python base image and the PostgreSQL image, and opens pull requests. CI tests every pull request; nothing is merged by itself.

The Dockerfile installs from `requirements.txt`; the tests use `uv.lock`. CI checks that both contain the same versions. Dependabot updates `requirements.txt`, but sometimes only part of `uv.lock`; CI then fails with "requirements.txt is out of date". Fix it on the branch of the pull request by bringing `uv.lock` to the versions in `requirements.txt` (needs [uv](https://docs.astral.sh/uv/), on macOS `brew install uv`):

```bash
git fetch origin && git switch <branch-of-the-pull-request>
uv lock $(grep -E '^[a-z0-9._-]+==' requirements.txt | sed -E 's/ *;.*//; s/^/--upgrade-package /')
git commit -am "Update uv.lock to the versions in requirements.txt" && git push
```

After a change of your own in `pyproject.toml` it is the other way round: run `uv lock`, then `uv export --no-dev --no-hashes --no-emit-project -o requirements.txt`.

## License

No license has been chosen yet. Add one (for example MIT) if others should be able to reuse
the code.
