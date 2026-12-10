-- Reference schema for a NEW, EMPTY database only. Not a production schema dump.
-- Use tools/init_reference_db.py for local SQLite. No automatic execution by API.
-- Existing Turso databases require independent schema inspection and backup.
CREATE TABLE users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL
);
CREATE TABLE games (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    platform TEXT NOT NULL,
    release_date TEXT,
    in_budget INTEGER DEFAULT 1,
    cover_url TEXT
);
CREATE TABLE store_offers (
    id INTEGER PRIMARY KEY,
    game_id INTEGER NOT NULL,
    store_name TEXT NOT NULL,
    price REAL NOT NULL,
    order_number TEXT,
    url TEXT
);
CREATE TABLE collections (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    platform TEXT NOT NULL,
    release_date TEXT,
    date_added TEXT DEFAULT CURRENT_TIMESTAMP,
    cover_url TEXT
);
CREATE INDEX games_user_id ON games(user_id);
CREATE INDEX store_offers_game_id ON store_offers(game_id);
CREATE INDEX collections_user_date ON collections(user_id, date_added, id);
