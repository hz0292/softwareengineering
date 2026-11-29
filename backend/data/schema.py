"""SQLite 表结构。

字段名使用英文，状态字段保存中文枚举值，便于直接查询与排查。
所有时间使用 ISO-8601 文本保存。
"""

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    user_id       TEXT PRIMARY KEY,
    account       TEXT NOT NULL UNIQUE,
    name          TEXT NOT NULL,
    phone         TEXT NOT NULL,
    role          TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    is_active     INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS account_requests (
    request_id      TEXT PRIMARY KEY,
    account         TEXT NOT NULL,
    name            TEXT NOT NULL,
    phone           TEXT NOT NULL,
    role            TEXT NOT NULL,
    password_hash   TEXT NOT NULL,
    source          TEXT NOT NULL,
    requester_id    TEXT REFERENCES users(user_id),
    requester_name  TEXT NOT NULL DEFAULT '',
    status          TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    reviewed_by     TEXT REFERENCES users(user_id),
    reviewed_by_name TEXT NOT NULL DEFAULT '',
    reviewed_at     TEXT,
    review_note     TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS profile_changes (
    request_id      TEXT PRIMARY KEY,
    target_type     TEXT NOT NULL,
    target_id       TEXT NOT NULL,
    target_name     TEXT NOT NULL DEFAULT '',
    requester_id    TEXT NOT NULL REFERENCES users(user_id),
    requester_name  TEXT NOT NULL,
    payload         TEXT NOT NULL,
    before_snapshot TEXT NOT NULL DEFAULT '{}',
    status          TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    reviewed_by     TEXT REFERENCES users(user_id),
    reviewed_by_name TEXT NOT NULL DEFAULT '',
    reviewed_at     TEXT,
    review_note     TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_profile_changes_status
    ON profile_changes(status, target_type);
CREATE INDEX IF NOT EXISTS idx_profile_changes_target
    ON profile_changes(target_type, target_id, status);

CREATE TABLE IF NOT EXISTS addresses (
    address_id  TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL REFERENCES users(user_id),
    contact     TEXT NOT NULL,
    phone       TEXT NOT NULL,
    detail      TEXT NOT NULL,
    region_code TEXT NOT NULL,
    longitude   REAL NOT NULL DEFAULT 0,
    latitude    REAL NOT NULL DEFAULT 0,
    is_default  INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS stores (
    store_id        TEXT PRIMARY KEY,
    merchant_id     TEXT NOT NULL REFERENCES users(user_id),
    name            TEXT NOT NULL,
    business_hours  TEXT NOT NULL,
    contact         TEXT NOT NULL,
    status          TEXT NOT NULL,
    sales           INTEGER NOT NULL DEFAULT 0,
    address         TEXT NOT NULL,
    region_code     TEXT NOT NULL,
    longitude       REAL NOT NULL DEFAULT 0,
    latitude        REAL NOT NULL DEFAULT 0,
    violation_count INTEGER NOT NULL DEFAULT 0,
    description     TEXT NOT NULL DEFAULT '',
    area_name       TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS delivery_ranges (
    range_id        TEXT PRIMARY KEY,
    store_id        TEXT NOT NULL REFERENCES stores(store_id) ON DELETE CASCADE,
    region_code     TEXT NOT NULL,
    area_name       TEXT NOT NULL,
    max_distance_km REAL NOT NULL DEFAULT 5
);

CREATE TABLE IF NOT EXISTS categories (
    category_id TEXT PRIMARY KEY,
    store_id    TEXT NOT NULL REFERENCES stores(store_id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    sort_order  INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS dishes (
    dish_id       TEXT PRIMARY KEY,
    store_id      TEXT NOT NULL REFERENCES stores(store_id) ON DELETE CASCADE,
    category_id   TEXT NOT NULL REFERENCES categories(category_id),
    name          TEXT NOT NULL,
    price_cents   INTEGER NOT NULL,
    -- 库存字段已废弃，仅保留以兼容旧数据库；可售状态由 sold_out 控制
    stock         INTEGER NOT NULL,
    sold_out      INTEGER NOT NULL DEFAULT 0,
    shelf_status  TEXT NOT NULL,
    sales         INTEGER NOT NULL DEFAULT 0,
    description   TEXT NOT NULL DEFAULT '',
    image_url     TEXT NOT NULL DEFAULT '',
    updated_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS carts (
    cart_id     TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL REFERENCES users(user_id),
    store_id    TEXT NOT NULL REFERENCES stores(store_id),
    created_at  TEXT NOT NULL,
    UNIQUE(customer_id, store_id)
);

CREATE TABLE IF NOT EXISTS cart_items (
    cart_item_id INTEGER PRIMARY KEY AUTOINCREMENT,
    cart_id      TEXT NOT NULL REFERENCES carts(cart_id) ON DELETE CASCADE,
    dish_id      TEXT NOT NULL REFERENCES dishes(dish_id),
    quantity     INTEGER NOT NULL,
    added_at     TEXT NOT NULL,
    UNIQUE(cart_id, dish_id)
);

CREATE TABLE IF NOT EXISTS orders (
    order_no          TEXT PRIMARY KEY,
    customer_id       TEXT NOT NULL REFERENCES users(user_id),
    store_id          TEXT NOT NULL REFERENCES stores(store_id),
    created_at        TEXT NOT NULL,
    goods_cents       INTEGER NOT NULL,
    delivery_fee_cents INTEGER NOT NULL,
    total_cents       INTEGER NOT NULL,
    status            TEXT NOT NULL,
    payment_status    TEXT NOT NULL,
    refund_status     TEXT,
    address_snapshot  TEXT NOT NULL,
    contact_snapshot  TEXT NOT NULL,
    phone_snapshot    TEXT NOT NULL,
    region_code       TEXT NOT NULL,
    longitude         REAL NOT NULL DEFAULT 0,
    latitude          REAL NOT NULL DEFAULT 0,
    remark            TEXT NOT NULL DEFAULT '',
    cancel_reason     TEXT NOT NULL DEFAULT '',
    completed_at      TEXT
);

CREATE TABLE IF NOT EXISTS order_items (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    order_no         TEXT NOT NULL REFERENCES orders(order_no) ON DELETE CASCADE,
    dish_id          TEXT NOT NULL,
    dish_name        TEXT NOT NULL,
    category_name    TEXT NOT NULL,
    unit_price_cents INTEGER NOT NULL,
    quantity         INTEGER NOT NULL,
    amount_cents     INTEGER NOT NULL,
    remark           TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS payments (
    payment_id     TEXT PRIMARY KEY,
    order_no       TEXT NOT NULL UNIQUE REFERENCES orders(order_no) ON DELETE CASCADE,
    channel        TEXT NOT NULL,
    amount_cents   INTEGER NOT NULL,
    status         TEXT NOT NULL,
    paid_at        TEXT,
    transaction_no TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS delivery_tasks (
    task_id           TEXT PRIMARY KEY,
    order_no          TEXT NOT NULL REFERENCES orders(order_no) ON DELETE CASCADE,
    store_id          TEXT NOT NULL REFERENCES stores(store_id),
    courier_id        TEXT REFERENCES users(user_id),
    allocation_method TEXT NOT NULL,
    status            TEXT NOT NULL,
    created_at        TEXT NOT NULL,
    accepted_at       TEXT,
    picked_at         TEXT,
    delivered_at      TEXT,
    failed_reason     TEXT NOT NULL DEFAULT '',
    distance_km       REAL NOT NULL DEFAULT 0,
    area_code         TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS refunds (
    refund_id   TEXT PRIMARY KEY,
    order_no    TEXT NOT NULL REFERENCES orders(order_no) ON DELETE CASCADE,
    payment_id  TEXT NOT NULL REFERENCES payments(payment_id),
    amount_cents INTEGER NOT NULL,
    reason      TEXT NOT NULL,
    status      TEXT NOT NULL,
    channel     TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    refunded_at TEXT
);

CREATE TABLE IF NOT EXISTS order_status_changes (
    record_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    order_no      TEXT NOT NULL REFERENCES orders(order_no) ON DELETE CASCADE,
    from_status   TEXT NOT NULL,
    to_status     TEXT NOT NULL,
    changed_at    TEXT NOT NULL,
    operator_id   TEXT NOT NULL,
    operator_name TEXT NOT NULL,
    reason        TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS notifications (
    notification_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         TEXT NOT NULL REFERENCES users(user_id),
    notice_type     TEXT NOT NULL,
    content         TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    result          TEXT NOT NULL DEFAULT '已发送'
);

CREATE TABLE IF NOT EXISTS operation_logs (
    log_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    operator_id   TEXT NOT NULL,
    operator_name TEXT NOT NULL,
    operated_at   TEXT NOT NULL,
    target        TEXT NOT NULL,
    action        TEXT NOT NULL,
    result        TEXT NOT NULL,
    reason        TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_dishes_store ON dishes(store_id);
CREATE INDEX IF NOT EXISTS idx_dishes_category ON dishes(category_id);
CREATE INDEX IF NOT EXISTS idx_orders_customer ON orders(customer_id, created_at);
CREATE INDEX IF NOT EXISTS idx_orders_store ON orders(store_id, status);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
CREATE INDEX IF NOT EXISTS idx_tasks_status ON delivery_tasks(status, area_code);
CREATE INDEX IF NOT EXISTS idx_tasks_courier ON delivery_tasks(courier_id, status);
CREATE INDEX IF NOT EXISTS idx_status_changes_order ON order_status_changes(order_no);
CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_logs_time ON operation_logs(operated_at);
CREATE INDEX IF NOT EXISTS idx_account_requests_status ON account_requests(status, created_at);
CREATE INDEX IF NOT EXISTS idx_account_requests_account ON account_requests(account, status);
"""
