-- Every stat row also keeps the player's birthdate (player_stat/goalie_stat.born): the league site's for its rows, Swehockey's roster
-- page for the rows that source fills. Rows without a uuid or athlete id (all of the Swehockey-only leagues) are identified by name and
-- birthdate, so a player who changes club is one person and two same-name players of one club are two. Every stage is read again once.
ALTER TABLE player_stat ADD COLUMN IF NOT EXISTS born text;
ALTER TABLE goalie_stat ADD COLUMN IF NOT EXISTS born text;
DO $$
DECLARE c record;
BEGIN
  FOR c IN SELECT conrelid::regclass AS tbl, conname FROM pg_constraint
           WHERE contype = 'u' AND conrelid IN ('player_stat'::regclass, 'goalie_stat'::regclass) LOOP
    EXECUTE format('ALTER TABLE %s DROP CONSTRAINT %I', c.tbl, c.conname);
  END LOOP;
END $$;
ALTER TABLE player_stat ADD UNIQUE NULLS NOT DISTINCT (league, season, stage, player_uuid, athlete_id, born, player_name, team_code);
ALTER TABLE goalie_stat ADD UNIQUE NULLS NOT DISTINCT (league, season, stage, player_uuid, athlete_id, born, player_name, team_code);
-- Rows with neither a uuid nor an athlete id are Swehockey's: they are deleted so the stage is filled from it again (with birthdates).
DELETE FROM loaded WHERE step = 'stats';
DELETE FROM player_stat WHERE player_uuid IS NULL AND athlete_id IS NULL;
DELETE FROM goalie_stat WHERE player_uuid IS NULL AND athlete_id IS NULL;
DELETE FROM import_state WHERE key LIKE 'refresh:%';
