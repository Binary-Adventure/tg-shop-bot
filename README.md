# tg-shop-bot

[![tests](https://github.com/Binary-Adventure/tg-shop-bot/actions/workflows/tests.yml/badge.svg)](https://github.com/Binary-Adventure/tg-shop-bot/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-3da639?style=flat-square)](LICENSE)

A Telegram shop you can run yourself: catalogue with options, cart, promo codes, bonuses, payment by card or Stars, a Mini App storefront, and an admin both in the chat and on the web. One process, SQLite, no subscription.

I wrote it after looking at what shop builders like Botobot and TvoyBot actually sell, and noticing that the first version of this bot only took an order. This one covers the same ground with source you can read and change. It began as a freelance order for "a bot that takes orders", so the demo is a pizzeria.

<p align="center"><img src="docs/telegram.png" alt="Main menu of the bot" width="260"></p>

249 tests, no network and no bot token needed: `python -m pytest` takes about 22 seconds.

## Run it

```bash
pip install -r requirements.txt
cp .env.example .env          # PowerShell: Copy-Item .env.example .env
# BOT_TOKEN from @BotFather, your own telegram id in ADMIN_IDS
python -m bot --demo          # pizzeria; `--demo shop` seeds a general shop
python -m pytest
```

The bot long-polls, so the command does not return. Stop it with Ctrl+C. `--demo` fills the catalogue only when it is empty, and adds sizes, add-ons and a `WELCOME10` promo code. The schema is migrated on every start: new columns and tables are added, data stays.

## What the customer gets

- Catalogue with photos, product card, options (a required size, optional add-ons with a price surcharge), search, favorites.
- Cart stored in SQLite, so it survives a restart. "Repeat last order" refills it, skipping what is gone.
- Checkout: delivery or pickup, address, delivery fee, minimum order, promo code, bonuses (up to 50% of the goods), choice of payment.
- Bonus balance, order history with statuses, a message on every status change.

![Checkout screen with a promo code](docs/checkout.png)

## Payment

`PAYMENT_METHODS` takes any of `cod` (on receipt), `card` (Telegram Payments) and `stars` (Telegram Stars). Card needs `PAYMENT_PROVIDER_TOKEN`; without it the method is not offered. A Star costs `STAR_PRICE_KOP` kopecks and the total is rounded up, so the shop never undercharges.

| Situation | What happens |
|---|---|
| Online order not paid yet | Stored, but hidden from the admin queue, stats and notifications |
| Nobody pays within 30 minutes | Order cancelled, bonuses and promo use returned (checked every 10 minutes while the bot runs) |
| Telegram repeats `successful_payment` | The admins are notified once |
| The amount or the order differs at `pre_checkout` | Charge refused |
| Money arrives for an order that is already closed (expired, or a second invoice) | The owner gets the charge id in the chat and refunds by hand; the customer is told |
| Double tap on "Confirm" | One order: the second tap finds the cart empty |
| Invoice refused by Telegram | Order cancelled, bonuses and promo use returned, cart restored |
| Promo code used up between screen and order | Nothing is written, the customer is told |
| Total is zero after discounts | Invoice is not sent, order is taken as cash |

## What the owner gets

Everything below works in the chat (`/admin`, only for ids in `ADMIN_IDS`).

- Order queue with status filters; accept, ready, handed out or decline straight from the new-order message. Cashback (`BONUS_PERCENT`) is credited once, when an order is handed out.
- Products: price, description, category, photo, hide or delete (a product that was ever ordered is hidden instead). Options in one line: `Размер*: 30 см, 40 см +100` is a required pick-one group, `Добавки+: Сыр +50` is pick-many.
- Promo codes in one line: `LETO10 10%` or `WELCOME 200 min=1000 uses=50 days=30`.
- Broadcast to everyone who wrote to the bot, with a preview and a delivered/failed report.
- Abandoned-cart reminder after `CART_REMINDER_HOURS`: one message per cart, never for a cart older than 48 hours.

With `WEBAPP_URL` set, the same data is available on the web:

- `/admin` panel: orders with status buttons, product price, stock and visibility, promo codes. Photos, descriptions, options and broadcasts stay in the chat. Login is a one-time link the bot hands to an admin (10 minutes, only its hash is stored); the session cookie is `HttpOnly` and `SameSite=Strict`, every POST carries a CSRF token.
- Mini App storefront with a product sheet, options and a cart. Telegram's `initData` is verified with the HMAC from the Telegram docs. The order itself is placed in the chat, where delivery, promo code and payment live.

![Mini App: storefront and product sheet](docs/miniapp.png)

Telegram opens a Mini App only over HTTPS. For a demo any tunnel to `WEB_PORT` (8080) works. `cloudflared` could not reach its edge from my network, `ssh -R 80:127.0.0.1:8080 nokey@localhost.run` did.

## How it is built

One process: the bot, the reminder loop and the web server share one event loop and one SQLite connection, so there is a single writer.

<details>
<summary>Layout</summary>

```text
bot/
  main.py            polling, reminders, web server, error handler
  config.py          .env parsing
  payments.py        invoices, Stars conversion, pre_checkout guard
  order_view.py      one place that shows an order and changes its status
  broadcast.py       mailing, about 20 messages a second
  reminders.py       abandoned carts
  admin_parse.py     one-line forms: promo codes, option groups
  db/                schema.sql, migrate.py, repo.py, options.py, promo.py, demo.py
  handlers/          start, catalog, browse, cart, checkout, payment, orders, admin, admin_shop
  keyboards/         inline keyboards, no text inside
  web/               app.py (Mini App API), auth.py, panel.py, templates/, static/index.html
tests/               fakes for Telegram objects, no network
```

</details>

Tables: `categories`, `products`, `option_groups`, `options`, `users`, `cart_items`, `favorites`, `orders`, `order_items`, `order_events`, `promo_codes`, `bonus_ledger`, `broadcasts`, `web_tokens`.

Four things the schema is opinionated about:

- prices are integer kopecks, never floats;
- `order_items` keeps a snapshot of title, price and chosen options, so editing a product never rewrites past orders;
- a product that appears in an order cannot be deleted, only hidden;
- the bonus balance is the sum of `bonus_ledger` rows, never an updated counter.

## Configuration

| Variable | Meaning |
|---|---|
| `BOT_TOKEN` | from @BotFather |
| `ADMIN_IDS` | comma-separated telegram ids that get `/admin` and order notifications |
| `DB_PATH` | `data/shop.db` by default |
| `SHOP_NAME`, `TZ` | greeting, and the timezone of the daily summary |
| `MIN_ORDER_KOP`, `DELIVERY_FEE_KOP` | the names say kopecks, the values are in rubles; `0` disables |
| `PICKUP_ENABLED` | `0` hides pickup |
| `PAYMENT_METHODS` | `cod`, `card`, `stars`, comma-separated; default `cod` |
| `PAYMENT_PROVIDER_TOKEN` | from @BotFather > Payments; use the test one first |
| `STAR_PRICE_KOP` | kopecks per Star, default 150 |
| `BONUS_PERCENT` | cashback percent, `0` disables bonuses |
| `CART_REMINDER_HOURS` | `0` disables reminders |
| `WEBAPP_URL`, `WEB_PORT` | public HTTPS address of the web part, empty means no web part; port 8080 by default |
| `PANEL_SECRET` | signs the panel session cookie; empty means a random key at every start, so a restart logs you out |

## Known issues

- Card and Stars payments were verified only up to the invoice: a 432-Star invoice was shown in a real chat, but nothing was ever charged. There are no fiscal receipts (54-FZ).
- Refunds are manual: the bot reports a payment it cannot attach to an order, it does not return the money itself.
- The Mini App was opened in Telegram Desktop only, not on a phone.
- The web panel has no screenshot here and no photo upload.
- Product photos are stored as Telegram `file_id`. Moving the shop to another bot loses them. The Mini App fetches them from Telegram and keeps them in an in-memory cache.
- One shop per bot.
- Customer name, phone, address and comment are plain text in SQLite. Protect the database like any customer data.
- A broadcast has no unsubscribe and no queue: it runs while the process lives. Reminders also run only while the process is up.
- `WEBAPP_URL` is read at start, changing it needs a restart. Free tunnels change address and throttle traffic: localhost.run slowed requests to seconds during the demo.
- The daily summary counts by the shop's timezone while SQLite timestamps are UTC, so an order near midnight can land in the other day.

## License

MIT, see [LICENSE](LICENSE).
