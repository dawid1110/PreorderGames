-- Run after migration. Read-only counts; no user records or secrets.
SELECT 'games_missing_metadata' AS check_name,COUNT(*) AS problems FROM games g LEFT JOIN ph36_game_meta m ON m.game_id=g.id WHERE m.game_id IS NULL
UNION ALL SELECT 'collections_missing_metadata',COUNT(*) FROM collections c LEFT JOIN ph36_collection_meta m ON m.collection_id=c.id WHERE m.collection_id IS NULL
UNION ALL SELECT 'orphan_game_metadata',COUNT(*) FROM ph36_game_meta m LEFT JOIN games g ON g.id=m.game_id WHERE g.id IS NULL
UNION ALL SELECT 'orphan_collection_metadata',COUNT(*) FROM ph36_collection_meta m LEFT JOIN collections c ON c.id=m.collection_id WHERE c.id IS NULL;
SELECT name FROM sqlite_master WHERE type='trigger' AND name IN ('ph36_game_insert','ph36_game_update','ph36_game_delete','ph36_offer_insert','ph36_offer_update','ph36_offer_delete','ph36_collection_insert','ph36_collection_update','ph36_collection_delete') ORDER BY name;
-- Expect 0 problems in each row and exactly 9 trigger names.
