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
