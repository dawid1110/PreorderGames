-- Run on isolated staging and the restored backup, before/after migration.
SELECT name, sql FROM sqlite_master WHERE name LIKE 'ph36_%' ORDER BY name;
SELECT COUNT(*) AS existing_sessions, COALESCE(SUM(minutes),0) AS existing_minutes FROM ph36_play_sessions;
PRAGMA integrity_check;
