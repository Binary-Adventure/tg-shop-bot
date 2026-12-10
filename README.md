# tg-shop-bot

[![tests](https://github.com/Binary-Adventure/tg-shop-bot/actions/workflows/tests.yml/badge.svg)](https://github.com/Binary-Adventure/tg-shop-bot/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-3da639?style=flat-square)](LICENSE)

A Telegram bot that takes orders for a small shop: a catalogue with photos, a cart, checkout with delivery or pickup, and orders arriving in the owner's chat with buttons. No online payments — the bot only collects the order, the money changes hands off-platform.

I wrote it because this is the most common paid bot job: "бот для приёма заказов". It runs with a demo pizzeria out of the box, so you can try the whole flow in a minute.

![Каталог в Telegram](docs/telegram.png)

102 tests, no network and no bot token needed: `python -m pytest` finishes in about 7 seconds.

## Run it

```bash
pip install -r requirements.txt
cp .env.example .env          # PowerShell: Copy-Item .env.example .env
# put BOT_TOKEN from @BotFather into .env, and your own id into ADMIN_IDS
python -m bot --demo          # demo pizzeria, 12 products
python -m pytest
```

`--demo` seeds the catalogue only if the products table is empty. Schema changes are applied on every start and are safe for an existing database: new columns are added, data stays.

## What it does

Customer:

1. `/start` → «Каталог», «Корзина», «Мои заказы».
2. Catalogue → category → product card with a photo, price and availability → «В корзину».
3. Cart: quantity up and down, total, «Оформить заказ». The cart survives a restart.
4. Checkout: name, phone (or the “send my phone” button), comment, then delivery or pickup. Delivery asks for an address and adds a fee; a minimum order can be enforced.
5. Confirmation screen with goods, fee and total, then the order number. «Мои заказы» shows the status.

Owner (`/admin`, only for ids from `ADMIN_IDS`):

1. New orders arrive as a message with «Принять» and «Отказ» right in it.
2. Queue with a status filter: new, accepted, ready, all.
3. Order card: items, goods total, delivery fee, address, contact, comment.
4. Statuses: новый → принят → готов → выдан, or отказ. The customer gets a message on every change.
5. Products: toggle availability, hide, attach a photo, change price, description and category, delete (a product that was ever ordered is hidden instead, so order history stays readable).
6. «Сводка за день»: orders, revenue of handed-out orders, average check.

![Админка и сводка за день](docs/admin.png)

## How it is built

```text
bot/
  main.py            polling, HTML by default, schema migration, error handler
  config.py          .env: BOT_TOKEN, ADMIN_IDS, DB_PATH, SHOP_NAME, TZ, MIN_ORDER_KOP, DELIVERY_FEE_KOP
  commands.py        set_my_commands: /start for everybody, /admin only in admin chats
  notify.py          send_safe: a blocked admin never breaks the order
  screen.py          one screen in place of another, text or photo
  cart.py            cart arithmetic, the cart itself lives in SQLite
  money.py           kopecks -> "459,50 ₽"
  texts.py           every user-visible string, HTML with escaping
  db/
    schema.sql       tables
    migrate.py       idempotent schema + missing columns
    repo.py          all SQL, one function per use case
    demo.py          demo pizzeria
  handlers/          start, catalog, cart, checkout, orders, admin
  keyboards/         inline and reply keyboards, no text inside
tests/               fakes for Telegram objects, no network
```

Data model:

```sql
categories(id, title, position, is_active)
products(id, category_id, title, price_kop, description, in_stock, quantity, is_active, photo_file_id)
users(tg_id PK, username, first_name, phone, created_at)
orders(id, user_id, status, total_kop, customer_name, phone, comment,
       delivery_type, address, delivery_fee_kop, created_at, updated_at)
order_items(id, order_id, product_id, title_snapshot, price_kop_snapshot, qty)
order_events(id, order_id, status, created_at)
cart_items(user_id, product_id, qty, updated_at)
```

Three things the schema is opinionated about:

- prices are integer kopecks, never floats;
- `order_items` keeps a snapshot of the title and the price, so editing a product never rewrites the history of past orders;
- a product that appears in `order_items` cannot be deleted, only hidden — the foreign key and the history both stay valid.

## Configuration

| Variable | Meaning |
|---|---|
| `BOT_TOKEN` | from @BotFather |
| `ADMIN_IDS` | comma-separated telegram ids that see `/admin` and get order notifications |
| `DB_PATH` | `data/shop.db` by default |
| `SHOP_NAME` | shown in the greeting |
| `TZ` | `Europe/Moscow` by default, used by the daily summary |
| `MIN_ORDER_KOP` | minimum order in rubles, `0` disables the check |
| `DELIVERY_FEE_KOP` | delivery fee in rubles, `0` makes delivery free |
| `PICKUP_ENABLED` | `0` hides pickup, delivery-only shop |

## Known issues

- Product photos are stored as Telegram `file_id`, not as files. Losing the bot (or moving the catalogue to another bot) loses the photos.
- One shop per bot. Two shops need two tokens.
- Customer name, phone, address and comment are stored as plain text in SQLite. If the bot is deployed somewhere shared, the database has to be protected like any other customer data.
- No online payment: by design, the order is a request, not a paid transaction.
- The daily summary counts by the shop's timezone but the timestamps in SQLite are UTC; a server clock that jumps can shift a boundary order into the previous day.
- Not tested in Docker or on Windows Server; the quick start targets a normal desktop.

## License

MIT, see [LICENSE](LICENSE).
