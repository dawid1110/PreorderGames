-- Optional READ-ONLY inspection for an operator on a verified database.
-- No customer data selected; review schema output privately.
SELECT type, name, tbl_name, sql
FROM sqlite_schema
WHERE type IN ('table', 'index', 'trigger', 'view')
ORDER BY type, name;
PRAGMA table_info(users);
PRAGMA table_info(games);
PRAGMA table_info(store_offers);
PRAGMA table_info(collections);
PRAGMA table_info(public_activity);
PRAGMA table_info(public_feedback);
PRAGMA table_info(public_terms_acceptance);
PRAGMA table_info(public_retired_users);
PRAGMA table_info(weekly_summary_runs);
