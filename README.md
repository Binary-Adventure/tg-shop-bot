# tg-shop-bot

[![tests](https://github.com/Binary-Adventure/tg-shop-bot/actions/workflows/tests.yml/badge.svg)](https://github.com/Binary-Adventure/tg-shop-bot/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-3da639?style=flat-square)](LICENSE)

A Telegram bot that takes orders for a small shop: a catalogue, a cart, a checkout, and the order lands in the owner's chat. No online payments — the bot only collects the order, the money changes hands off-platform.

I wrote it because this is the most common paid bot job: "бот для приёма заказов". It runs with a demo catalogue out of the box, so you can try the whole flow in a minute without touching a real shop.

![Каталог в Telegram](docs/telegram.png)

51 tests, no network and no bot token needed: `python -m pytest` finishes in about 3 seconds.

## Run it

```bash
pip install -r requirements.txt
cp .env.example .env          # PowerShell: Copy-Item .env.example .env
# put BOT_TOKEN from @BotFather into .env, and your own id into ADMIN_IDS
python -m bot --demo          # demo pizzeria, 12 products, throwaway-looking but real DB
python -m pytest
```

`--demo` seeds the catalogue only if the products table is empty, so a second start does nothing. Without `--demo` the bot starts with an empty catalogue and you add products from the admin chat.

## What it does

Customer:

1. `/start` → «Каталог», «Корзина», «Мои заказы».
2. Catalogue → category → product card with price and availability → «В корзину».
3. Cart: quantity up and down, total, «Оформить заказ».
4. Checkout: name, phone (or the “send my phone” button), comment, then a confirmation screen.
5. After confirming: order number, and «Мои заказы» shows its status.

Owner (`/admin`, only for ids from `ADMIN_IDS`):

1. Queue of new orders with a counter.
2. Order card: items, total, name, phone, comment.
3. Statuses: новый → принят → готов → выдан, or отказ. The customer gets a message on every change.
4. Products: price and state, toggle availability, hide and bring back, add a new product (name → price → category).

## How it is built

```text
bot/
  main.py            polling, dispatcher wiring, schema migration on start
  config.py          .env: BOT_TOKEN, ADMIN_IDS, DB_PATH, SHOP_NAME, TZ
  cart.py            cart rules (add, clamp, total) and its FSM storage
  money.py           kopecks -> "459,50 ₽"
  texts.py           every user-visible string, HTML with escaping
  db/
    schema.sql       6 tables, see below
    migrate.py       idempotent schema application
    repo.py          all SQL, one function per use case
    demo.py          demo pizzeria
  handlers/          start, catalog, cart, checkout, orders, admin
  keyboards/         inline and reply keyboards, no text inside
tests/               fakes for Telegram objects, no network
```

Data model:

```sql
categories(id, title, position, is_active)
products(id, category_id, title, price_kop, description, in_stock, quantity, is_active)
users(tg_id PK, username, first_name, phone, created_at)
orders(id, user_id, status, total_kop, customer_name, phone, comment, created_at, updated_at)
order_items(id, order_id, product_id, title_snapshot, price_kop_snapshot, qty)
order_events(id, order_id, status, created_at)
```

Two things the schema is opinionated about:

- prices are integer kopecks, never floats;
- `order_items` keeps a snapshot of the title and the price, so editing a product never rewrites the history of past orders.

## Configuration

| Variable | Meaning |
|---|---|
| `BOT_TOKEN` | from @BotFather |
| `ADMIN_IDS` | comma-separated telegram ids that see `/admin` and get order notifications |
| `DB_PATH` | `data/shop.db` by default |
| `SHOP_NAME` | shown in the greeting |
| `TZ` | `Europe/Moscow` by default |

## Known issues

- A cart lives in memory: restarting the bot empties carts. Orders are in SQLite and survive.
- No product photos. A product is a title, a price and a description; photos are the next step, not a promise.
- One shop per bot. Two shops need two tokens.
- Customer name, phone and comment are stored as plain text in SQLite. That is the contract: if the bot is deployed somewhere shared, the database has to be protected like any other customer data.
- The phone button is a Telegram reply keyboard; a client can also type the number by hand, and both paths are tested, but the rendering differs between desktop and mobile clients.
- Not tested on Windows Server or in Docker; the quick start targets a normal desktop.

## License

MIT, see [LICENSE](LICENSE).
