-- team_stat was first loaded from the team page's endpoints, which ignore the season: every season got the current one's numbers.
-- Drop those rows; the importer (now reading the per-season team tables) loads every season again on its next run.
DELETE FROM team_stat;
DELETE FROM import_state WHERE key = 'last_refresh';
