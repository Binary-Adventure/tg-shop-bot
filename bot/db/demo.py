"""Demo catalogue: a pizzeria, so screenshots never touch a real shop's data."""

import sqlite3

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


def seed_demo_catalogue(conn: sqlite3.Connection) -> int:
    """Insert the demo catalogue once. Returns the number of products inserted (0 if it is already there)."""
    if conn.execute("SELECT 1 FROM products LIMIT 1").fetchone():
        return 0

    inserted = 0
    for position, (category, items) in enumerate(DEMO_CATALOGUE.items()):
        cursor = conn.execute(
            "INSERT INTO categories (title, position) VALUES (?, ?)",
            (category, position),
        )
        for title, price_kop, description in items:
            conn.execute(
                """
                INSERT INTO products (category_id, title, price_kop, description)
                VALUES (?, ?, ?, ?)
                """,
                (cursor.lastrowid, title, price_kop, description),
            )
            inserted += 1
    conn.commit()
    return inserted
