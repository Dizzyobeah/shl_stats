-- Every stat row also keeps the numeric athlete id the league site lists the player under (player_stat/goalie_stat.athlete_id).
-- Seasons before ~2000 have no player uuid, so two players with one name were merged; the athlete id tells them apart.
-- Closed stages are fetched again once (the refresh is queued to do it): their rows are replaced with rows that carry the id.
ALTER TABLE player_stat ADD COLUMN IF NOT EXISTS athlete_id text;
ALTER TABLE goalie_stat ADD COLUMN IF NOT EXISTS athlete_id text;
DELETE FROM loaded WHERE step = 'stats' AND league IN ('shl', 'sdhl');
DELETE FROM import_state WHERE key IN ('refresh:shl', 'refresh:sdhl');
-- Two athletes can share a name and a club in one season (a forward and a goalie in the skater table), so the athlete id is part of
-- the key; with the old key the second row was silently dropped.
DO $$
DECLARE c record;
BEGIN
  FOR c IN SELECT conrelid::regclass AS tbl, conname FROM pg_constraint
           WHERE contype = 'u' AND conrelid IN ('player_stat'::regclass, 'goalie_stat'::regclass) LOOP
    EXECUTE format('ALTER TABLE %s DROP CONSTRAINT %I', c.tbl, c.conname);
  END LOOP;
END $$;
ALTER TABLE player_stat ADD UNIQUE NULLS NOT DISTINCT (league, season, stage, player_uuid, athlete_id, player_name, team_code);
ALTER TABLE goalie_stat ADD UNIQUE NULLS NOT DISTINCT (league, season, stage, player_uuid, athlete_id, player_name, team_code);
