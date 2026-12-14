-- The club's uuid on each player and goalie row (team pages). Rows stored before it existed get it by fetching their closed stage
-- again: un-mark those stages and ask for a refresh now (the importer runs its daily refresh when last_refresh is missing).
-- Swehockey rows (no player uuid) have no club uuid on any source, so their stages stay as they are.
ALTER TABLE player_stat ADD COLUMN IF NOT EXISTS team_uuid text;
ALTER TABLE goalie_stat ADD COLUMN IF NOT EXISTS team_uuid text;
DELETE FROM loaded WHERE step = 'stats' AND (league, season, stage) IN (
  SELECT league, season, stage FROM player_stat WHERE team_uuid IS NULL AND player_uuid IS NOT NULL
  UNION SELECT league, season, stage FROM goalie_stat WHERE team_uuid IS NULL AND player_uuid IS NOT NULL);
DELETE FROM import_state WHERE key = 'last_refresh';
