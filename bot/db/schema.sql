-- tg-shop-bot schema. Prices are integer kopecks, never floats.
CREATE TABLE IF NOT EXISTS categories (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT    NOT NULL,
    position    INTEGER NOT NULL DEFAULT 0,
    is_active   INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS products (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    category_id INTEGER NOT NULL REFERENCES categories(id),
    title       TEXT    NOT NULL,
    price_kop   INTEGER NOT NULL CHECK (price_kop >= 0),
    description TEXT    NOT NULL DEFAULT '',
    in_stock    INTEGER NOT NULL DEFAULT 1,
    quantity    INTEGER,
    is_active   INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS users (
    tg_id       INTEGER PRIMARY KEY,
    username    TEXT,
    first_name  TEXT,
    phone       TEXT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS orders (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER NOT NULL REFERENCES users(tg_id),
    status        TEXT    NOT NULL DEFAULT 'new'
                          CHECK (status IN ('new', 'accepted', 'ready', 'declined', 'done')),
    total_kop     INTEGER NOT NULL CHECK (total_kop >= 0),
    customer_name TEXT    NOT NULL DEFAULT '',
    phone         TEXT    NOT NULL DEFAULT '',
    comment       TEXT    NOT NULL DEFAULT '',
    delivery_type TEXT    NOT NULL DEFAULT 'pickup'
                          CHECK (delivery_type IN ('pickup', 'delivery')),
    address       TEXT    NOT NULL DEFAULT '',
    delivery_fee_kop INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at    TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Title and price are copied here so editing a product never rewrites order history.
CREATE TABLE IF NOT EXISTS order_items (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id          INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    product_id        INTEGER NOT NULL REFERENCES products(id),
    title_snapshot    TEXT    NOT NULL,
    price_kop_snapshot INTEGER NOT NULL CHECK (price_kop_snapshot >= 0),
    qty               INTEGER NOT NULL CHECK (qty > 0)
);

CREATE TABLE IF NOT EXISTS order_events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id   INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    status     TEXT    NOT NULL,
    created_at TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- One row per cart line. user_id is the Telegram id and has no foreign key: a customer may have a cart
-- before the first /start is stored. A deleted product takes its lines with it.
-- option_ids is the sorted, comma-separated list of chosen options ('' for none): the same pizza in 30 and
-- 40 cm is two lines. reminded_at marks the abandoned-cart reminder that was already sent for this cart.
CREATE TABLE IF NOT EXISTS cart_items (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    product_id  INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    option_ids  TEXT    NOT NULL DEFAULT '',
    qty         INTEGER NOT NULL CHECK (qty > 0),
    updated_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    reminded_at TEXT,
    UNIQUE (user_id, product_id, option_ids)
);

-- A size or an add-on set of a product. 'single' = pick one (size), 'multi' = pick any (extra cheese).
CREATE TABLE IF NOT EXISTS option_groups (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    title      TEXT    NOT NULL,
    kind       TEXT    NOT NULL DEFAULT 'single' CHECK (kind IN ('single', 'multi')),
    required   INTEGER NOT NULL DEFAULT 0,
    position   INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS options (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id        INTEGER NOT NULL REFERENCES option_groups(id) ON DELETE CASCADE,
    title           TEXT    NOT NULL,
    price_delta_kop INTEGER NOT NULL DEFAULT 0,
    is_active       INTEGER NOT NULL DEFAULT 1,
    position        INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS favorites (
    user_id    INTEGER NOT NULL,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    PRIMARY KEY (user_id, product_id)
);

-- kind 'percent': value is 1..100; kind 'fixed': value is kopecks. expires_at is a UTC 'YYYY-MM-DD HH:MM:SS'.
CREATE TABLE IF NOT EXISTS promo_codes (
    code          TEXT    PRIMARY KEY,
    kind          TEXT    NOT NULL CHECK (kind IN ('percent', 'fixed')),
    value         INTEGER NOT NULL CHECK (value > 0),
    min_order_kop INTEGER NOT NULL DEFAULT 0,
    max_uses      INTEGER,
    used_count    INTEGER NOT NULL DEFAULT 0,
    expires_at    TEXT,
    is_active     INTEGER NOT NULL DEFAULT 1
);

-- Bonus balance is the sum of delta_kop: accrual is positive, spending negative. Never an updated counter.
CREATE TABLE IF NOT EXISTS bonus_ledger (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    delta_kop  INTEGER NOT NULL,
    order_id   INTEGER REFERENCES orders(id),
    reason     TEXT    NOT NULL DEFAULT '',
    created_at TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS broadcasts (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    text          TEXT    NOT NULL,
    photo_file_id TEXT,
    status        TEXT    NOT NULL DEFAULT 'sending' CHECK (status IN ('sending', 'done')),
    sent          INTEGER NOT NULL DEFAULT 0,
    failed        INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Web panel login: the bot hands an admin a one-time link, the token is stored hashed.
CREATE TABLE IF NOT EXISTS web_tokens (
    token_hash TEXT PRIMARY KEY,
    tg_id      INTEGER NOT NULL,
    expires_at TEXT    NOT NULL,
    used       INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_products_category ON products(category_id, is_active);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status, created_at);
CREATE INDEX IF NOT EXISTS idx_categories_position ON categories(position, is_active);
