"""Demo catalogues, so screenshots never touch a real shop's data. Two presets: a pizzeria and a general shop."""

import sqlite3

from bot.db import options
from bot.db import promo as promo_repo

# title, price in kopecks, description
DEMO_CATALOGUE = {
    "Пицца": [
        ("Маргарита", 45900, "Томатный соус, моцарелла, базилик"),
        ("Пепперони", 54900, "Пепперони, моцарелла, томатный соус"),
        ("Четыре сыра", 59900, "Моцарелла, дорблю, чеддер, пармезан"),
        ("Гавайская", 57900, "Ветчина, ананас, моцарелла"),
        ("Мясная", 64900, "Ветчина, бекон, пепперони, говядина"),
    ],
    "Напитки": [
        ("Кола 0,5", 14900, "Классическая, охлаждённая"),
        ("Лимонад домашний", 19900, "Лимон, мята, газированная вода"),
        ("Морс клюквенный", 17900, "Клюква, сахар, вода"),
    ],
    "Десерты": [
        ("Тирамису", 29900, "Маскарпоне, эспрессо, савоярди"),
        ("Чизкейк", 27900, "Сливочный сыр, песочная основа"),
        ("Брауни", 24900, "Тёмный шоколад, грецкий орех"),
        ("Панна котта", 25900, "Сливки, ваниль, ягодный соус"),
    ],
}

# product title -> option groups: (title, kind, required, [(option, price delta in kopecks)])
PIZZA_OPTIONS = [
    ("Размер", "single", True, [("25 см", 0), ("30 см", 10000), ("35 см", 18000)]),
    ("Добавки", "multi", False, [("Двойной сыр", 7000), ("Бекон", 9000), ("Халапеньо", 4000)]),
]
DEMO_OPTIONS = {
    **{title: PIZZA_OPTIONS for title, _, _ in DEMO_CATALOGUE["Пицца"]},
    "Лимонад домашний": [("Объём", "single", True, [("0,3 л", 0), ("0,5 л", 5000)])],
}

SHOP_CATALOGUE = {
    "Выпечка": [
        ("Круассан с миндалём", 18900, "Слоёное тесто, миндальный крем"),
        ("Булочка с корицей", 14900, "Свежая, с сахарной глазурью"),
        ("Багет деревенский", 12900, "На закваске, хрустящая корка"),
    ],
    "Напитки": [
        ("Капучино", 19900, "Эспрессо на зерне свежей обжарки и взбитое молоко"),
        ("Раф солёная карамель", 27900, "Сливки, ваниль, солёная карамель"),
        ("Морс клюквенный", 15900, "Клюква, сахар, вода"),
    ],
    "Десерты": [
        ("Чизкейк Нью-Йорк", 26900, "Сливочный сыр, песочная основа"),
        ("Брауни с фундуком", 22900, "Тёмный шоколад, фундук"),
    ],
}
SHOP_OPTIONS = {
    "Капучино": [
        ("Размер", "single", True, [("250 мл", 0), ("350 мл", 5000), ("450 мл", 9000)]),
        ("Добавки", "multi", False, [("Ванильный сироп", 4000), ("Корица", 2000), ("Растительное молоко", 6000)]),
    ],
}

PRESETS = {
    "pizza": (DEMO_CATALOGUE, DEMO_OPTIONS),
    "shop": (SHOP_CATALOGUE, SHOP_OPTIONS),
}


def seed_demo_catalogue(conn: sqlite3.Connection, preset: str = "pizza", with_extras: bool = False) -> int:
    """Insert a demo catalogue once. with_extras adds the option groups (sizes, add-ons) and a WELCOME10 promo
    code: that is what `--demo` shows, while the plain catalogue keeps tests free of the size picker.
    Returns the number of products inserted (0 if the catalogue is not empty)."""
    if preset not in PRESETS:
        raise ValueError(f"unknown demo preset {preset!r}, choose from {sorted(PRESETS)}")
    if conn.execute("SELECT 1 FROM products LIMIT 1").fetchone():
        return 0

    catalogue, option_groups = PRESETS[preset]
    inserted = 0
    for position, (category, items) in enumerate(catalogue.items()):
        cursor = conn.execute(
            "INSERT INTO categories (title, position) VALUES (?, ?)",
            (category, position),
        )
        for title, price_kop, description in items:
            product_id = conn.execute(
                "INSERT INTO products (category_id, title, price_kop, description) VALUES (?, ?, ?, ?)",
                (cursor.lastrowid, title, price_kop, description),
            ).lastrowid
            for group_title, kind, required, choices in (option_groups.get(title, []) if with_extras else []):
                group_id = options.add_group(conn, product_id, group_title, kind, required)
                for choice, delta in choices:
                    options.add_option(conn, group_id, choice, delta)
            inserted += 1
    conn.commit()
    if with_extras:
        promo_repo.create_promo(conn, "WELCOME10", "percent", 10)
    return inserted
