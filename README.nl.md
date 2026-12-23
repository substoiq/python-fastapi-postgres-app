# Python FastAPI PostgreSQL app

[🇬🇧 English](README.md) · 🇳🇱 Nederlands

Een kleine REST API voor een webwinkel, gebouwd met **FastAPI**, **SQLAlchemy 2**,
**Pydantic 2** en **PostgreSQL**. Het is dezelfde winkel als
[python-flask-postgres-api](https://github.com/substoiq/python-flask-postgres-api), met
dezelfde endpoints en dezelfde database, maar geschreven met FastAPI. Leg je de twee
repository's naast elkaar, dan zie je wat elk framework voor je doet.

- Categorieën, producten, klanten en bestellingen, plus statistieken
- Interactieve documentatie op `/docs`, gegenereerd uit de code
- Zoeken, filteren, sorteren en pagineren
- Een bestelling boekt de voorraad af binnen één transactie, met rijvergrendeling
- Regels die PostgreSQL zelf afdwingt: unieke namen, foreign keys, check constraints
- Tests draaien tegen een echte PostgreSQL; Docker Compose start alles met één commando

## Inhoud

- [Snel starten met Docker](#snel-starten-met-docker)
- [Lokaal draaien](#lokaal-draaien)
- [Interactieve documentatie](#interactieve-documentatie)
- [Endpoints](#endpoints)
- [Uitproberen met curl](#uitproberen-met-curl)
- [Fouten](#fouten)
- [Hoe FastAPI gebruikt wordt](#hoe-fastapi-gebruikt-wordt)
- [Flask en FastAPI naast elkaar](#flask-en-fastapi-naast-elkaar)
- [Wat PostgreSQL toevoegt](#wat-postgresql-toevoegt)
- [Projectindeling](#projectindeling)
- [Tests](#tests)
- [Configuratie](#configuratie)
- [Ideeën voor vervolgstappen](#ideeën-voor-vervolgstappen)

## Snel starten met Docker

```bash
docker compose up --build -d
docker compose exec api python -m shop_api.cli seed    # optioneel: demogegevens
curl http://localhost:8000/products
```

Open daarna <http://localhost:8000/docs>.

Dit start twee containers: `db` (PostgreSQL 17) en `api` (de FastAPI-app onder uvicorn). De API
wacht tot de database verbindingen accepteert en maakt bij het starten zijn tabellen aan. De
gegevens staan in het Docker-volume `pgdata` en overleven een herstart. `docker compose down -v`
verwijdert alles, ook de gegevens.

## Lokaal draaien

Je hebt Python 3.11+ en [uv](https://docs.astral.sh/uv/) nodig. Alleen de database draait in
Docker:

```bash
docker compose up -d db                      # PostgreSQL op localhost:5432
uv sync                                      # maakt .venv en installeert de dependencies
uv run python -m shop_api.cli init-db        # maakt de tabellen aan
uv run python -m shop_api.cli seed           # optioneel: demogegevens
uv run uvicorn shop_api.main:app --reload    # http://localhost:8000
```

Zonder uv: `python -m venv .venv`, activeer hem, `pip install -r requirements.txt`, en laat
`uv run` weg in de commando's hierboven.

Liever je eigen PostgreSQL? Maak een database aan en laat `DATABASE_URL` ernaar wijzen, zie
[Configuratie](#configuratie).

## Interactieve documentatie

FastAPI bouwt een OpenAPI-beschrijving uit de type hints en Pydantic-modellen in de code en
biedt die in drie vormen aan:

| URL             | Wat                                                                  |
| --------------- | -------------------------------------------------------------------- |
| `/docs`         | Swagger UI: lees de API en probeer elk endpoint uit vanuit de browser |
| `/redoc`        | ReDoc: dezelfde informatie als naslagpagina                          |
| `/openapi.json` | Het ruwe OpenAPI-document, voor tools en codegeneratoren             |

Niets in deze documentatie is met de hand geschreven, dus ze kan niet uit de pas lopen met de
code.

## Endpoints

| Methode                 | URL                              | Wat het doet                                       |
| ----------------------- | -------------------------------- | -------------------------------------------------- |
| GET                     | `/`                              | Verwijzingen naar de documentatie                  |
| GET                     | `/health`                        | 200 als de app en de database bereikbaar zijn      |
| GET                     | `/stats`                         | Aantallen, omzet, bestsellers, lage voorraad       |
| GET, POST               | `/categories`                    | Categorieën opvragen / aanmaken                    |
| GET, PUT, PATCH, DELETE | `/categories/{id}`               | Eén categorie                                      |
| GET                     | `/categories/{id}/products`      | Producten in een categorie                         |
| GET, POST               | `/products`                      | Producten opvragen / aanmaken                      |
| GET, PUT, PATCH, DELETE | `/products/{id}`                 | Eén product                                        |
| GET, POST               | `/customers`                     | Klanten opvragen / aanmaken                        |
| GET, PUT, PATCH, DELETE | `/customers/{id}`                | Eén klant                                          |
| GET                     | `/customers/{id}/orders`         | Bestellingen van een klant                         |
| GET, POST               | `/orders`                        | Bestellingen opvragen / een bestelling plaatsen    |
| GET, PATCH              | `/orders/{id}`                   | Eén bestelling / de status wijzigen                |

`PUT` vervangt een record (alle verplichte velden moeten erin staan), `PATCH` wijzigt alleen
de velden die je meestuurt.

### Lijsten

Elke lijst is gepagineerd en ziet er zo uit:

```json
{"items": [...], "page": 1, "per_page": 20, "total": 12, "pages": 1}
```

| Parameter                 | Waar                                | Betekenis                                          |
| ------------------------- | ----------------------------------- | -------------------------------------------------- |
| `page`, `per_page`        | alle lijsten                        | Paginanummer (vanaf 1) en paginagrootte (1–100)    |
| `q`                       | categorieën, producten, klanten     | Zoeken in de naam (en e-mail), hoofdletterongevoelig |
| `category_id`             | producten                           | Alleen deze categorie                              |
| `min_price`, `max_price`  | producten                           | Prijsbereik                                        |
| `in_stock`                | producten                           | `true`: op voorraad, `false`: uitverkocht          |
| `sort`                    | producten                           | `id`, `name`, `price`, `qty`, `created_at`; met `-` ervoor aflopend |
| `status`, `customer_id`   | bestellingen                        | Bestellingen filteren                              |
| `low_stock_threshold`     | stats                               | Voorraad die als laag telt (standaard 5)           |

Een onbekende parameter bij een lijst is een fout (422), zodat een tikfout nooit stilletjes
alles teruggeeft.

### Velden

| Resource   | Velden die je meestuurt                                                   |
| ---------- | ------------------------------------------------------------------------- |
| Categorie  | `name` (verplicht, uniek), `description`                                  |
| Product    | `name` (verplicht, uniek), `price` (verplicht), `qty` (verplicht), `description`, `category_id` |
| Klant      | `name` (verplicht), `email` (verplicht, uniek)                            |
| Bestelling | `customer_id`, `items`: een lijst van `{"product_id": ..., "quantity": ...}` |

Prijzen mag je als getal of als tekst sturen, met hooguit twee decimalen, en krijg je altijd
terug als tekst, zoals `"89.95"`. Geld wordt opgeslagen als `NUMERIC(10, 2)`; een JSON-float
kan niet elk bedrag exact weergeven.

### Bestellingen

Een bestelling begint als `pending`. Met `PATCH /orders/{id}` en `{"status": "..."}` zet je hem
door:

```text
pending ──> paid ──> shipped
   │          │
   └──────────┴────> cancelled
```

Een bestelling plaatsen verlaagt de voorraad; annuleren zet de artikelen terug. Een bestelling
bewaart de prijs van dat moment, dus een latere prijswijziging verandert oude bestellingen
niet.

## Uitproberen met curl

Na `seed`:

```bash
API=http://localhost:8000

# Zoeken, sorteren en pagineren
curl "$API/products?q=pi&sort=-price&per_page=5"
curl "$API/products?category_id=2&in_stock=true"

# Een categorie aanmaken en een product daarin
curl -X POST $API/categories -H 'Content-Type: application/json' \
     -d '{"name": "Tools", "description": "Soldering and more"}'
curl -X POST $API/products -H 'Content-Type: application/json' \
     -d '{"name": "Soldering iron", "price": 34.95, "qty": 8, "category_id": 5}'

# Alleen de voorraad wijzigen
curl -X PATCH $API/products/13 -H 'Content-Type: application/json' -d '{"qty": 20}'

# Een bestelling plaatsen, betalen en de totalen bekijken
curl -X POST $API/orders -H 'Content-Type: application/json' \
     -d '{"customer_id": 1, "items": [{"product_id": 1, "quantity": 2}, {"product_id": 5, "quantity": 1}]}'
curl -X PATCH $API/orders/1 -H 'Content-Type: application/json' -d '{"status": "paid"}'
curl $API/stats
```

Het antwoord op de bestelling:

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

## Fouten

Fouten hebben de vorm van FastAPI zelf, met alles onder `detail`. Bij 404, 405 en 409 is dat
een zin:

```json
{"detail": "Not enough stock for: HC-SR04."}
```

Bij 422 is het een lijst met één regel per probleem; `loc` zegt waar het probleem zit:

```json
{"detail": [{"type": "greater_than_equal", "loc": ["body", "price"],
             "msg": "Input should be greater than or equal to 0", "input": -5, "ctx": {"ge": 0}}]}
```

| Code | Wanneer                                                                           |
| ---- | --------------------------------------------------------------------------------- |
| 404  | Het record of de URL bestaat niet                                                 |
| 405  | De methode is niet toegestaan op deze URL                                         |
| 409  | Dubbele naam of e-mail, iets verwijderen dat nog in gebruik is, te weinig voorraad, een statuswijziging die niet mag |
| 422  | De body, de query string of het id is ongeldig; ook een body die geen geldige JSON is |
| 503  | Alleen `/health`: de database is niet bereikbaar                                  |

Bij een 409 die uit een database-constraint komt, eindigt de zin met de uitleg van PostgreSQL
zelf, bijvoorbeeld `Key (email)=(ada@example.com) already exists.`

## Hoe FastAPI gebruikt wordt

De stukken code die het lezen waard zijn:

| Onderwerp              | Waar                     | Wat er gebeurt                                                            |
| ---------------------- | ------------------------ | ------------------------------------------------------------------------- |
| Request body's         | `schemas.py`             | Een Pydantic-model als parametertype: FastAPI leest, valideert en documenteert het |
| Create / Update / Out  | `schemas.py`             | Drie modellen per resource; in `Update` is elk veld optioneel, voor PATCH |
| Gedeeltelijk wijzigen  | `routers/products.py`    | `model_dump(exclude_unset=True)` geeft alleen de velden die de client stuurde |
| Antwoorden             | `routers/*.py`           | `response_model=` maakt JSON van SQLAlchemy-objecten en filtert de velden |
| Query strings          | `schemas.py`, `routers/` | Een Pydantic-model met `Query()`: filters worden gevalideerd zoals een body |
| Generieke paginering   | `schemas.py`             | `Page[ProductOut]`: één envelopmodel, hergebruikt voor elke lijst         |
| Dependency injection   | `database.py`            | `SessionDep` geeft elk request een eigen databasesessie en sluit die daarna |
| Eigen foutafhandeling  | `errors.py`              | Constraint-fouten van PostgreSQL worden 409-antwoorden                    |
| Application factory    | `main.py`                | Met `create_app()` draaien de tests tegen hun eigen database              |

De endpoints zijn gewone `def`-functies, geen `async def`. FastAPI voert die uit in een
threadpool. Dat past bij de normale (blokkerende) SQLAlchemy-sessie en houdt de code
makkelijk te volgen.

## Flask en FastAPI naast elkaar

Dezelfde winkel in beide repository's:

| Onderwerp           | Flask-versie                                   | FastAPI-versie                                |
| ------------------- | ---------------------------------------------- | --------------------------------------------- |
| Validatie           | marshmallow-schema's, met de hand aangeroepen  | Pydantic-modellen, toegepast via type hints   |
| Documentatie        | De README                                      | Gegenereerd: `/docs`, `/redoc`, `/openapi.json` |
| Databasesessie      | `db.session` van Flask-SQLAlchemy              | Een dependency: `session: SessionDep`         |
| Vorm van fouten     | `{"error": {"code", "name", "message"}}`       | `{"detail": ...}`                             |
| Ongeldige JSON      | 400, verkeerde `Content-Type` 415              | 422 voor beide                                |
| Prijs `9.999`       | Afgerond naar `10.00`                          | Geweigerd (422)                               |
| Een te groot id     | 404                                            | 422                                           |
| Server              | gunicorn (WSGI)                                | uvicorn (ASGI)                                |
| Commando's          | `flask init-db`, `flask seed`                  | `python -m shop_api.cli init-db` / `seed`     |
| Modellen, SQL, tests | Hetzelfde                                     | Hetzelfde                                     |

## Wat PostgreSQL toevoegt

| Onderwerp           | Waar                          | Wat er gebeurt                                                               |
| ------------------- | ----------------------------- | ---------------------------------------------------------------------------- |
| Driver              | `database.py`                 | psycopg 3; `postgres://`-URL's worden omgezet naar `postgresql+psycopg://`   |
| Exact geld          | `models.py`, `schemas.py`     | `NUMERIC(10, 2)` en Python `Decimal` in plaats van floats                    |
| Constraints         | `models.py`                   | Unique, foreign key en check constraints bewaken de gegevens, wie er ook schrijft |
| Transacties         | `routers/orders.py`           | Bestelling, bestelregels en voorraad wijzigen samen of helemaal niet         |
| Rijvergrendeling    | `routers/orders.py`           | `SELECT ... FOR UPDATE` voorkomt dat twee requests hetzelfde laatste artikel verkopen |
| Zoeken              | `routers/products.py`         | `ILIKE`, de hoofdletterongevoelige `LIKE` van PostgreSQL                     |
| Aggregaties         | `routers/system.py`           | `/stats` laat de database tellen met `SUM` en `GROUP BY`                     |
| Tijdstempels        | `models.py`                   | `timestamptz`-kolommen die de database zelf invult (`now()`)                 |
| Tabellen aanmaken   | `cli.py`, `Dockerfile`        | `init-db` draait één keer vóór de workers starten, niet in elke worker       |

De rijvergrendeling heeft een eigen test: acht threads bestellen hetzelfde product terwijl er
twee op voorraad zijn. Precies twee bestellingen slagen. Zonder `FOR UPDATE` faalt die test.

## Projectindeling

```text
shop_api/
├── main.py            application factory, de app
├── database.py        engine en de sessie per request
├── models.py          tabellen: Category, Product, Customer, Order, OrderItem
├── schemas.py         Pydantic-modellen voor body's, query strings en antwoorden
├── errors.py          hulpfuncties voor 404 / 409 / 422, constraint-fouten als 409
├── pagination.py      paginate
├── cli.py             init-db, seed
└── routers/
    ├── system.py      /, /health, /stats
    ├── categories.py
    ├── products.py
    ├── customers.py
    └── orders.py
tests/                 pytest, tegen een echte PostgreSQL
docker-compose.yml     PostgreSQL + API
Dockerfile
```

## Tests

De tests hebben een eigen PostgreSQL-database nodig, omdat ze vóór elke test alle tabellen
leegmaken. `docker compose up -d db` maakt er een aan met de naam `shop_test`.

```bash
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

Een andere database: zet `TEST_DATABASE_URL`. De tests gebruiken nooit `DATABASE_URL`, dus ze
kunnen je ontwikkelgegevens niet wissen.

GitHub Actions draait dezelfde controles bij elke push, met PostgreSQL als service-container,
en een tweede job bouwt het image en test de Compose-opstelling.

## Configuratie

| Variabele           | Standaard                                                  | Betekenis                       |
| ------------------- | ---------------------------------------------------------- | ------------------------------- |
| `DATABASE_URL`      | `postgresql+psycopg://shop:shop@localhost:5432/shop`       | De database van de app          |
| `TEST_DATABASE_URL` | `postgresql+psycopg://shop:shop@localhost:5432/shop_test`  | De database van de tests        |

De inloggegevens `shop` / `shop` in `docker-compose.yml` zijn voor lokale ontwikkeling. Gebruik
een eigen wachtwoord, uit een omgevingsvariabele of een secret, voor alles wat van buitenaf
bereikbaar is.

## Ideeën voor vervolgstappen

- Migraties met Alembic, zodat het schema kan wijzigen met behoud van gegevens
- Authenticatie met de security-hulpmiddelen van FastAPI, bijvoorbeeld API-keys of OAuth2 met JWT
- `async def`-endpoints met de async-sessie van SQLAlchemy
- Full-text search met `tsvector` van PostgreSQL in plaats van `ILIKE`
- Een `JSONB`-kolom voor vrije productkenmerken

## Updates van afhankelijkheden

[Dependabot](.github/dependabot.yml) kijkt één keer per maand of er nieuwere versies zijn van de Python-pakketten, de GitHub Actions, de Python-basisimage en de PostgreSQL-image, en opent dan pull requests. CI test elke pull request; er wordt niets vanzelf gemerged.

De Dockerfile installeert uit `requirements.txt`; de tests gebruiken `uv.lock`. CI controleert dat in beide dezelfde versies staan. Dependabot werkt `requirements.txt` bij, maar `uv.lock` soms maar gedeeltelijk; CI faalt dan met "requirements.txt is out of date". Los het op de branch van de pull request op door `uv.lock` gelijk te trekken met de versies in `requirements.txt` (hiervoor heb je [uv](https://docs.astral.sh/uv/) nodig, op macOS `brew install uv`):

```bash
git fetch origin && git switch <branch-van-de-pull-request>
uv lock $(grep -E '^[a-z0-9._-]+==' requirements.txt | sed -E 's/ *;.*//; s/^/--upgrade-package /')
git commit -am "Update uv.lock to the versions in requirements.txt" && git push
```

Na een eigen wijziging in `pyproject.toml` is het andersom: draai `uv lock` en daarna `uv export --no-dev --no-hashes --no-emit-project -o requirements.txt`.

## Licentie

Er is nog geen licentie gekozen. Voeg er een toe (bijvoorbeeld MIT) als anderen de code moeten
kunnen hergebruiken.
