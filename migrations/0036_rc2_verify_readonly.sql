SELECT name FROM sqlite_master WHERE type='table' AND name='ph36_play_intents';
PRAGMA table_info(ph36_play_intents);
SELECT COUNT(*) AS mismatched_live_receipts FROM ph36_play_intents i JOIN ph36_play_sessions s ON s.id=i.session_id WHERE s.user_id<>i.user_id OR s.collection_id<>i.collection_id OR s.played_on<>i.played_on OR s.minutes<>i.minutes;
