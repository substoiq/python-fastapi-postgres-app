"""Command line: ``python -m shop_api.cli init-db`` and ``... seed``."""

from __future__ import annotations

import argparse
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .database import make_engine
from .models import Base, Category, Customer, Product

DEMO_PRODUCTS = {
    "Boards": [
        ("Raspberry Pi 5 8GB", "Single-board computer", "89.95", 12),
        ("Raspberry Pi Pico 2", "Microcontroller board", "5.95", 150),
        ("ESP32-S3 DevKit", "Wi-Fi and Bluetooth microcontroller", "14.50", 40),
        ("Arduino Uno R4", "Classic microcontroller board", "24.95", 25),
    ],
    "Sensors": [
        ("BME280", "Temperature, humidity and pressure sensor", "7.95", 80),
        ("DS18B20", "Waterproof temperature probe", "4.50", 3),
        ("HC-SR04", "Ultrasonic distance sensor", "2.95", 0),
    ],
    "Displays": [
        ('OLED 0.96"', "128x64 I2C display", "6.95", 60),
        ('E-paper 2.9"', "Low-power e-ink display", "21.00", 4),
    ],
    "Accessories": [
        ("USB-C power supply 27W", "Official Pi 5 power supply", "13.95", 30),
        ("Jumper wires", "Set of 120 wires", "3.50", 200),
        ("Breadboard 830", "Solderless breadboard", "4.95", 75),
    ],
}

DEMO_CUSTOMERS = [
    ("Ada Lovelace", "ada@example.com"),
    ("Grace Hopper", "grace@example.com"),
    ("Linus Torvalds", "linus@example.com"),
]


def init_db(session: Session) -> None:
    """Create the tables that do not exist yet (keeps existing data)."""
    Base.metadata.create_all(session.get_bind())
    print("Database tables are ready.")


def seed(session: Session) -> None:
    """Insert demo data, but only into an empty database."""
    if session.scalar(select(func.count()).select_from(Category)):
        print("The database already contains data; nothing added.")
        return
    for category_name, products in DEMO_PRODUCTS.items():
        category = Category(name=category_name)
        for name, description, price, qty in products:
            category.products.append(
                Product(name=name, description=description, price=Decimal(price), qty=qty)
            )
        session.add(category)
    session.add_all(Customer(name=name, email=email) for name, email in DEMO_CUSTOMERS)
    session.commit()
    n_products = sum(len(p) for p in DEMO_PRODUCTS.values())
    print(
        f"Added {len(DEMO_PRODUCTS)} categories, {n_products} products "
        f"and {len(DEMO_CUSTOMERS)} customers."
    )


COMMANDS = {"init-db": init_db, "seed": seed}


def main() -> None:
    parser = argparse.ArgumentParser(description="Shop API maintenance commands")
    parser.add_argument("command", choices=COMMANDS)
    args = parser.parse_args()
    with Session(make_engine()) as session:
        COMMANDS[args.command](session)


if __name__ == "__main__":
    main()
