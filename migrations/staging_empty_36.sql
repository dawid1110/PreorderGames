-- ONLY for a NEW EMPTY staging database. Never production.
BEGIN IMMEDIATE;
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

-- Additive migration for Preorder Hub 3.2. Back up and inspect the actual schema first.
-- No changes to the existing games, store_offers, collections or users rows.
CREATE TABLE IF NOT EXISTS public_activity (
    user_id INTEGER PRIMARY KEY,
    last_active TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS public_feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('idea', 'bug', 'other')),
    message TEXT NOT NULL CHECK (length(message) BETWEEN 10 AND 2000),
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS public_feedback_user_date ON public_feedback(user_id, created_at);
CREATE TABLE IF NOT EXISTS public_terms_acceptance (
    user_id INTEGER PRIMARY KEY,
    version TEXT NOT NULL,
    accepted_at TEXT NOT NULL
);
-- Never reallocate a retired user ID to a new account: old JWTs may still exist.
-- Contains only the retired numeric ID, no login, hash or game data.
CREATE TABLE IF NOT EXISTS public_retired_users (
    id INTEGER PRIMARY KEY
);

-- Apply once before enabling the Telegram cron. No existing records are modified.
CREATE TABLE IF NOT EXISTS weekly_summary_runs (
    user_id INTEGER NOT NULL,
    week_start TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('sending', 'sent', 'uncertain')),
    PRIMARY KEY (user_id, week_start)
);

-- Additive migration; execute once in a backed-up staging database first.
-- No changes to existing rows except initial metadata snapshots in new tables.

CREATE TABLE IF NOT EXISTS ph36_game_meta (game_id INTEGER PRIMARY KEY, version TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'planned', delivery_date TEXT);
CREATE TABLE IF NOT EXISTS ph36_offer_history (id INTEGER PRIMARY KEY AUTOINCREMENT, game_id INTEGER NOT NULL, observed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, store_name TEXT NOT NULL, price REAL NOT NULL);
CREATE INDEX IF NOT EXISTS ph36_offer_history_game ON ph36_offer_history(game_id,id);
CREATE TABLE IF NOT EXISTS ph36_collection_meta (collection_id INTEGER PRIMARY KEY, version TEXT NOT NULL, format TEXT NOT NULL DEFAULT 'unknown', edition TEXT NOT NULL DEFAULT '', box_location TEXT NOT NULL DEFAULT '', cartridge_location TEXT NOT NULL DEFAULT '', dlc TEXT NOT NULL DEFAULT '', play_status TEXT NOT NULL DEFAULT 'backlog', progress INTEGER NOT NULL DEFAULT 0, session_minutes INTEGER NOT NULL DEFAULT 30, offline INTEGER NOT NULL DEFAULT 0, genre TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS ph36_purchases (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, collection_id INTEGER, title TEXT NOT NULL, platform TEXT NOT NULL, store_name TEXT, amount_cents INTEGER, purchased_on TEXT, order_number TEXT, source_offers TEXT NOT NULL DEFAULT '[]', offer_history TEXT NOT NULL DEFAULT '[]', recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, version TEXT NOT NULL DEFAULT (lower(hex(randomblob(16)))));
CREATE INDEX IF NOT EXISTS ph36_purchases_owner ON ph36_purchases(user_id,id);
CREATE TABLE IF NOT EXISTS ph36_play_sessions (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, collection_id INTEGER NOT NULL, played_on TEXT NOT NULL, minutes INTEGER NOT NULL CHECK(minutes BETWEEN 1 AND 1440));
CREATE INDEX IF NOT EXISTS ph36_play_owner ON ph36_play_sessions(user_id,collection_id,id);
CREATE TABLE IF NOT EXISTS ph36_sessions (sid TEXT PRIMARY KEY, user_id INTEGER NOT NULL, refresh_hash TEXT NOT NULL UNIQUE, expires_at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS ph36_sessions_owner ON ph36_sessions(user_id,expires_at);
INSERT OR IGNORE INTO ph36_game_meta(game_id,version) SELECT id,lower(hex(randomblob(16))) FROM games;
INSERT OR IGNORE INTO ph36_collection_meta(collection_id,version) SELECT id,lower(hex(randomblob(16))) FROM collections;
CREATE TRIGGER IF NOT EXISTS ph36_game_insert AFTER INSERT ON games BEGIN INSERT OR REPLACE INTO ph36_game_meta(game_id,version) VALUES(new.id,lower(hex(randomblob(16)))); END;
CREATE TRIGGER IF NOT EXISTS ph36_game_update AFTER UPDATE ON games BEGIN UPDATE ph36_game_meta SET version=lower(hex(randomblob(16))) WHERE game_id=new.id; END;
CREATE TRIGGER IF NOT EXISTS ph36_game_delete AFTER DELETE ON games BEGIN DELETE FROM ph36_game_meta WHERE game_id=old.id; DELETE FROM ph36_offer_history WHERE game_id=old.id; END;
CREATE TRIGGER IF NOT EXISTS ph36_offer_insert AFTER INSERT ON store_offers BEGIN UPDATE ph36_game_meta SET version=lower(hex(randomblob(16))) WHERE game_id=new.game_id; INSERT INTO ph36_offer_history(game_id,store_name,price) VALUES(new.game_id,new.store_name,new.price); END;
CREATE TRIGGER IF NOT EXISTS ph36_offer_delete AFTER DELETE ON store_offers BEGIN UPDATE ph36_game_meta SET version=lower(hex(randomblob(16))) WHERE game_id=old.game_id; END;
CREATE TRIGGER IF NOT EXISTS ph36_offer_update AFTER UPDATE ON store_offers BEGIN UPDATE ph36_game_meta SET version=lower(hex(randomblob(16))) WHERE game_id IN (old.game_id,new.game_id); INSERT INTO ph36_offer_history(game_id,store_name,price) VALUES(new.game_id,new.store_name,new.price); END;
CREATE TRIGGER IF NOT EXISTS ph36_collection_insert AFTER INSERT ON collections BEGIN INSERT OR REPLACE INTO ph36_collection_meta(collection_id,version) VALUES(new.id,lower(hex(randomblob(16)))); END;
CREATE TRIGGER IF NOT EXISTS ph36_collection_update AFTER UPDATE ON collections BEGIN UPDATE ph36_collection_meta SET version=lower(hex(randomblob(16))) WHERE collection_id=new.id; END;
CREATE TRIGGER IF NOT EXISTS ph36_collection_delete AFTER DELETE ON collections BEGIN DELETE FROM ph36_collection_meta WHERE collection_id=old.id; DELETE FROM ph36_play_sessions WHERE collection_id=old.id AND user_id=old.user_id; UPDATE ph36_purchases SET collection_id=NULL WHERE collection_id=old.id AND user_id=old.user_id; END;
COMMIT;

-- RC2: durable receipts. Existing sessions remain unchanged.
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS ph36_play_intents (
    user_id INTEGER NOT NULL,
    intent_id TEXT NOT NULL CHECK(length(intent_id)=32),
    collection_id INTEGER NOT NULL,
    played_on TEXT NOT NULL,
    minutes INTEGER NOT NULL CHECK(minutes BETWEEN 1 AND 1440),
    session_id INTEGER NOT NULL,
    PRIMARY KEY(user_id,intent_id)
);
COMMIT;
