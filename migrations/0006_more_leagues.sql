-- season.league was limited to 'shl' and 'sdhl'; the Swehockey-only leagues (HockeyAllsvenskan, Hockeyettan, NDHL, U19 Dam) use the same tables.
ALTER TABLE season DROP CONSTRAINT IF EXISTS season_league_check;
-- Run the daily refresh straight after start: it finds those leagues' seasons and loads them (nothing already stored is fetched again).
DELETE FROM import_state WHERE key = 'last_refresh';
