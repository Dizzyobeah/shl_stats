-- PostgreSQL schema. Applied idempotently on every start (db.init).
-- Two leagues share the tables: 'shl' (men, shl.se) and 'sdhl' (women, sdhl.se). Season-scoped rows carry the league.

CREATE TABLE IF NOT EXISTS season (
  league text NOT NULL DEFAULT 'shl' CHECK (league IN ('shl', 'sdhl')),
  name   text NOT NULL,                   -- '1975/1976'
  ssgt   text UNIQUE,                     -- regular-season id used by the stats API; NULL for seasons only Swehockey has (SDHL 2011/12-2015/16)
  state  text NOT NULL CHECK (state IN ('closed', 'active')),
  playoff_ssgt  text,                     -- the league site's playoff id, if it has one
  playoff_state text,                     -- 'active' until the playoffs end; a champion is only set once it is 'closed'
  swe_regular   int,                      -- stats.swehockey.se series ids
  swe_playoff   int,
  champion_id   text,                     -- the SM champion's team_id (from the final), NULL if not decided or unknown
  champion_name text,
  PRIMARY KEY (league, name)
);

CREATE TABLE IF NOT EXISTS team (
  team_id  text PRIMARY KEY,              -- stable club id, survives renames (ids differ between leagues)
  logo_url text,
  logo     bytea,                         -- the logo file itself
  logo_mime text,
  team_uuid text,                         -- the id shl.se/sdhl.se's games module uses for the club
  colour   text NOT NULL DEFAULT '#7a869a'  -- brand colour; hand-edit with UPDATE if it looks off
);

CREATE TABLE IF NOT EXISTS standing (
  league    text NOT NULL DEFAULT 'shl',
  season    text NOT NULL,
  team_id   text NOT NULL REFERENCES team(team_id),
  team_name text NOT NULL,                -- name used that season
  rank int NOT NULL, gp int, w int, otw int, l int, otl int, gf int, ga int, pts int,
  PRIMARY KEY (league, season, team_id),
  FOREIGN KEY (league, season) REFERENCES season(league, name)
);

-- Skater stats, one row per player per team per season and stage (regular season or playoffs). Old seasons have no player uuid.
-- Rows come from the league site; Swehockey rows (no uuid) only where the site has none for that season and stage.
CREATE TABLE IF NOT EXISTS player_stat (
  id bigserial PRIMARY KEY,
  league text NOT NULL DEFAULT 'shl',
  season text NOT NULL,
  player_uuid text,
  player_name text NOT NULL,
  team_code text NOT NULL,
  gp int, tp int, g int, a int, pim int, gwg int, ppg int, sog int, hits int, bks int,
  plus int, minus int, plus_minus int,
  toi_seconds int,                         -- average ice time per game; NULL where not recorded (SDHL has no TOI)
  stage text NOT NULL DEFAULT 'regular' CHECK (stage IN ('regular', 'playoffs')),
  FOREIGN KEY (league, season) REFERENCES season(league, name),
  UNIQUE NULLS NOT DISTINCT (league, season, stage, player_uuid, player_name, team_code)
);
-- Goalie stats, one row per goalie per team per season and stage. shl.se starts 2006/07 and sdhl.se 2016/17; Swehockey fills
-- SHL 2000/01-2005/06, SDHL's older seasons and SDHL's minutes. valid_ranking: shl.se's flag, or Swehockey's 40%-of-team-time rule.
CREATE TABLE IF NOT EXISTS goalie_stat (
  id bigserial PRIMARY KEY,
  league text NOT NULL DEFAULT 'shl',
  season text NOT NULL,
  player_uuid text,
  player_name text NOT NULL,
  team_code text NOT NULL,
  gp int, gpi int, svs int, ga int, w int, t int, l int, so int,
  mip_seconds int,                         -- minutes played, in seconds
  valid_ranking boolean NOT NULL DEFAULT false,  -- enough ice time to be ranked that season
  stage text NOT NULL DEFAULT 'regular' CHECK (stage IN ('regular', 'playoffs')),
  FOREIGN KEY (league, season) REFERENCES season(league, name),
  UNIQUE NULLS NOT DISTINCT (league, season, stage, player_uuid, player_name, team_code)
);
-- Upgrade a database created before the league column existed (one-time, guarded). Keeps every existing row, as 'shl'.
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'season' AND column_name = 'league') THEN
    ALTER TABLE standing DROP CONSTRAINT standing_season_fkey, DROP CONSTRAINT standing_pkey;
    ALTER TABLE player_stat DROP CONSTRAINT player_stat_season_fkey, DROP CONSTRAINT player_stat_season_player_uuid_player_name_team_code_key;
    ALTER TABLE goalie_stat DROP CONSTRAINT goalie_stat_season_fkey, DROP CONSTRAINT goalie_stat_season_player_uuid_player_name_team_code_key;
    ALTER TABLE season DROP CONSTRAINT season_pkey;
    ALTER TABLE season ADD COLUMN league text NOT NULL DEFAULT 'shl' CHECK (league IN ('shl', 'sdhl'));
    ALTER TABLE season ADD PRIMARY KEY (league, name);
    ALTER TABLE standing ADD COLUMN league text NOT NULL DEFAULT 'shl';
    ALTER TABLE standing ADD PRIMARY KEY (league, season, team_id);
    ALTER TABLE standing ADD FOREIGN KEY (league, season) REFERENCES season(league, name);
    ALTER TABLE player_stat ADD COLUMN league text NOT NULL DEFAULT 'shl';
    ALTER TABLE player_stat ADD FOREIGN KEY (league, season) REFERENCES season(league, name);
    ALTER TABLE player_stat ADD UNIQUE NULLS NOT DISTINCT (league, season, player_uuid, player_name, team_code);
    ALTER TABLE goalie_stat ADD COLUMN league text NOT NULL DEFAULT 'shl';
    ALTER TABLE goalie_stat ADD FOREIGN KEY (league, season) REFERENCES season(league, name);
    ALTER TABLE goalie_stat ADD UNIQUE NULLS NOT DISTINCT (league, season, player_uuid, player_name, team_code);
    DROP INDEX IF EXISTS player_stat_season;
    DROP INDEX IF EXISTS goalie_stat_season;
  END IF;
END $$;

-- Upgrade a database created before playoffs and Swehockey were added (one-time, guarded). Existing rows become 'regular'.
DO $$
DECLARE c record;
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'player_stat' AND column_name = 'stage') THEN
    FOR c IN SELECT conrelid::regclass AS tbl, conname FROM pg_constraint
             WHERE contype = 'u' AND conrelid IN ('player_stat'::regclass, 'goalie_stat'::regclass) LOOP
      EXECUTE format('ALTER TABLE %s DROP CONSTRAINT %I', c.tbl, c.conname);
    END LOOP;
    ALTER TABLE player_stat ADD COLUMN stage text NOT NULL DEFAULT 'regular' CHECK (stage IN ('regular', 'playoffs')),
      ADD UNIQUE NULLS NOT DISTINCT (league, season, stage, player_uuid, player_name, team_code);
    ALTER TABLE goalie_stat ADD COLUMN stage text NOT NULL DEFAULT 'regular' CHECK (stage IN ('regular', 'playoffs')),
      ADD UNIQUE NULLS NOT DISTINCT (league, season, stage, player_uuid, player_name, team_code);
    ALTER TABLE season ALTER COLUMN ssgt DROP NOT NULL, ADD COLUMN playoff_ssgt text, ADD COLUMN playoff_state text,
      ADD COLUMN swe_regular int, ADD COLUMN swe_playoff int, ADD COLUMN champion_id text, ADD COLUMN champion_name text;
  END IF;
END $$;

-- Older databases: the team uuid column (filled by the importer from the standings).
ALTER TABLE team ADD COLUMN IF NOT EXISTS team_uuid text;

-- Every game of a season and stage (league site: SHL all seasons, SDHL none; Swehockey's schedule fills SDHL).
CREATE TABLE IF NOT EXISTS game (
  league text NOT NULL, season text NOT NULL, stage text NOT NULL CHECK (stage IN ('regular', 'playoffs')),
  game_uuid text NOT NULL, played_on date NOT NULL,
  home_id text, away_id text,              -- team ids; NULL if the club is not in our team table
  home_name text, away_name text, home_goals int, away_goals int,
  decided_in text CHECK (decided_in IN ('ot', 'so', 'wo')),
  venue text, attendance int,
  FOREIGN KEY (league, season) REFERENCES season(league, name),
  PRIMARY KEY (league, season, stage, game_uuid)
);
CREATE INDEX IF NOT EXISTS game_home ON game (league, home_id);
CREATE INDEX IF NOT EXISTS game_away ON game (league, away_id);

-- A player's bio and portrait, one row per player and league (from the league site's profile page).
CREATE TABLE IF NOT EXISTS player (
  league text NOT NULL, player_uuid text NOT NULL, full_name text NOT NULL,
  birth_date text, nationality text, position text, shoots text, height_cm int, weight_kg int, photo_url text,
  PRIMARY KEY (league, player_uuid)
);

-- One row per player and game, from the league site's player game log (SHL only; sdhl.se serves empty logs).
CREATE TABLE IF NOT EXISTS skater_game (
  league text NOT NULL, season text NOT NULL, player_uuid text NOT NULL, played_on date NOT NULL,
  home_team text NOT NULL, away_team text NOT NULL, stage text NOT NULL, series text,
  g int, a int, tp int, plus_minus int, pim int, ppg int, shg int, gwg int, sog int, hits int,
  toi_seconds int,
  PRIMARY KEY (league, season, player_uuid, played_on, home_team, away_team, stage)
);
CREATE TABLE IF NOT EXISTS goalie_game (
  league text NOT NULL, season text NOT NULL, player_uuid text NOT NULL, played_on date NOT NULL,
  home_team text NOT NULL, away_team text NOT NULL, stage text NOT NULL, series text,
  gpi int, gs int, w int, t int, l int, so int, ga int, soga int, svs int, gaa numeric, svs_pct numeric,
  PRIMARY KEY (league, season, player_uuid, played_on, home_team, away_team, stage)
);
-- Players whose game log for a season is stored (closed seasons are then never fetched again).
CREATE TABLE IF NOT EXISTS game_log_done (
  league text NOT NULL, season text NOT NULL, player_uuid text NOT NULL,
  PRIMARY KEY (league, season, player_uuid)
);

-- What the importer has fetched completely for a closed season's stage ('stats' or 'games'; 'champion' on the playoffs).
-- Closed seasons are final, so they are not fetched again on a restart; active seasons are refreshed daily.
CREATE TABLE IF NOT EXISTS loaded (
  league text NOT NULL, season text NOT NULL, stage text NOT NULL CHECK (stage IN ('regular', 'playoffs')),
  step text NOT NULL CHECK (step IN ('stats', 'games', 'champion')),
  PRIMARY KEY (league, season, stage, step)
);
-- When the importer last ran its daily refresh (key 'last_refresh').
CREATE TABLE IF NOT EXISTS import_state (key text PRIMARY KEY, at timestamptz NOT NULL);
-- Databases loaded before these tables existed: a closed season's stage that already has rows counts as loaded. Runs on every start
-- (cheap), so it also catches anything the importer loaded in between.
INSERT INTO loaded (league, season, stage, step)
SELECT x.league, x.season, x.stage, 'stats' FROM
  (SELECT league, season, stage FROM player_stat UNION SELECT league, season, stage FROM goalie_stat) x
  JOIN season s ON s.league = x.league AND s.name = x.season
  WHERE s.state = 'closed' AND (x.stage = 'regular' OR COALESCE(s.playoff_state, s.state) = 'closed')
ON CONFLICT DO NOTHING;
INSERT INTO loaded (league, season, stage, step)
SELECT DISTINCT g.league, g.season, g.stage, 'games' FROM game g
  JOIN season s ON s.league = g.league AND s.name = g.season
  WHERE s.state = 'closed' AND (g.stage = 'regular' OR COALESCE(s.playoff_state, s.state) = 'closed')
ON CONFLICT DO NOTHING;
INSERT INTO loaded (league, season, stage, step)
SELECT league, name, 'playoffs', 'champion' FROM season WHERE champion_id IS NOT NULL
ON CONFLICT DO NOTHING;

CREATE INDEX IF NOT EXISTS player_stat_league_season ON player_stat (league, season);
CREATE INDEX IF NOT EXISTS goalie_stat_league_season ON goalie_stat (league, season);

-- Reference data: SHL regular seasons since 1975/76. SDHL seasons are discovered by the importer.
INSERT INTO season (name, ssgt, state) VALUES
  ('1975/1976', 'qd0-5CQVrIEto', 'closed'),
  ('1976/1977', 'qd0-5CQWNQ6Cw', 'closed'),
  ('1977/1978', 'qd0-5CQWQYJjb', 'closed'),
  ('1978/1979', 'qd0-5CQWxsYzm', 'closed'),
  ('1979/1980', 'qd0-5CQX93Ekl', 'closed'),
  ('1980/1981', 'qd0-5CQXn4pkJ', 'closed'),
  ('1981/1982', 'qd0-5CQYByJk6', 'closed'),
  ('1982/1983', 'qd0-5CQZmTheW', 'closed'),
  ('1983/1984', 'qd0-5CQZ94eMj', 'closed'),
  ('1984/1985', 'qd0-5CQaYsPib', 'closed'),
  ('1985/1986', 'qd0-5CQa3HY64', 'closed'),
  ('1986/1987', 'qd0-5CQaiwBqB', 'closed'),
  ('1987/1988', 'qd0-5CQaExUO8', 'closed'),
  ('1988/1989', 'qd0-5CQbnwTNV', 'closed'),
  ('1989/1990', 'qd0-5CQbrQuvd', 'closed'),
  ('1990/1991', 'qd0-5CQbwcrGs', 'closed'),
  ('1991/1992', 'qd0-5CQbKDrEO', 'closed'),
  ('1992/1993', 'qd0-5CQbEF1rD', 'closed'),
  ('1993/1994', 'qd0-5CQc7dAwg', 'closed'),
  ('1994/1995', 'qd0-5CQcHb2mg', 'closed'),
  ('1995/1996', 'qd0-5CQc12f1i0', 'closed'),
  ('1996/1997', 'qd0-5CQch1MV7', 'closed'),
  ('1997/1998', 'qd0-5CQdSoyqx', 'closed'),
  ('1998/1999', 'qd0-5CQdwMnQT', 'closed'),
  ('1999/2000', 'qd0-5CQd5046u', 'closed'),
  ('2000/2001', 'qd0-5CQdGMKGh', 'closed'),
  ('2001/2002', 'qd0-5CQdYHc7', 'closed'),
  ('2002/2003', 'qd0-5CQeWFdBV', 'closed'),
  ('2003/2004', 'qd0-5CQejMnON', 'closed'),
  ('2004/2005', 'qd0-5CQe1389C3', 'closed'),
  ('2005/2006', 'qd1-1Dcx14l48E', 'closed'),
  ('2006/2007', 'qd1-1DcxrY1mA', 'closed'),
  ('2007/2008', 'qd1-1DcxtDGno', 'closed'),
  ('2008/2009', 'qd1-1Dcx11CAvc', 'closed'),
  ('2009/2010', 'qd1-1DcyLm7VO', 'closed'),
  ('2010/2011', 'qQ9-1501YPPVa', 'closed'),
  ('2011/2012', 'qQ9-668f21iTv', 'closed'),
  ('2012/2013', 'qQ9-9fb6G9279', 'closed'),
  ('2013/2014', 'qQ9-670815aKU9', 'closed'),
  ('2014/2015', 'qQ9-48c3aqAwr', 'closed'),
  ('2015/2016', 'qQ9-8647IhdEb', 'closed'),
  ('2016/2017', 'qRh-1FuEGSokF', 'closed'),
  ('2017/2018', 'qTJ-32KJ5vS2O', 'closed'),
  ('2018/2019', 'qUv-YZf5HLUO', 'closed'),
  ('2019/2020', 'qWX-33ui11Wxd3', 'closed'),
  ('2020/2021', 'qY7-AdWvXPtqc', 'closed'),
  ('2021/2022', 'qZl-8qb98ZuHk', 'closed'),
  ('2022/2023', 'qbN-6KVfJw7PO', 'closed'),
  ('2023/2024', 'qcz-3Nwp4dmpw', 'closed'),
  ('2024/2025', 'qeb-73qtP8d19', 'closed'),
  ('2025/2026', 'iuzqg7dqk9', 'closed'),
  ('2026/2027', 'qa98unlbd6', 'active')
ON CONFLICT DO NOTHING;
