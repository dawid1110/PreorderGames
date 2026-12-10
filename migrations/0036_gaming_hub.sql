-- Additive migration; execute once in a backed-up staging database first.
-- No changes to existing rows except initial metadata snapshots in new tables.
BEGIN IMMEDIATE;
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
