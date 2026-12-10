-- PostgreSQL schema. Applied idempotently on every start (db.init).

CREATE TABLE IF NOT EXISTS season (
  name  text PRIMARY KEY,                 -- '1975/1976'
  ssgt  text NOT NULL UNIQUE,             -- StatNet id used by the shl.se API
  state text NOT NULL CHECK (state IN ('closed', 'active'))
);

CREATE TABLE IF NOT EXISTS team (
  team_id  text PRIMARY KEY,              -- stable club id, survives renames
  logo_url text,
  logo     bytea,                         -- the logo file itself
  logo_mime text,
  colour   text NOT NULL DEFAULT '#7a869a'  -- brand colour; hand-edit with UPDATE if it looks off
);

CREATE TABLE IF NOT EXISTS standing (
  season    text NOT NULL REFERENCES season(name),
  team_id   text NOT NULL REFERENCES team(team_id),
  team_name text NOT NULL,                -- name used that season
  rank int NOT NULL, gp int, w int, otw int, l int, otl int, gf int, ga int, pts int,
  PRIMARY KEY (season, team_id)
);

-- Regular-season skater stats, one row per player per team per season. Old seasons have no player uuid.
CREATE TABLE IF NOT EXISTS player_stat (
  id bigserial PRIMARY KEY,
  season text NOT NULL REFERENCES season(name),
  player_uuid text,
  player_name text NOT NULL,
  team_code text NOT NULL,
  gp int, tp int, g int, a int, pim int, gwg int, ppg int, sog int, hits int, bks int,
  plus int, minus int, plus_minus int,
  toi_seconds int,                         -- average ice time per game; NULL where not recorded
  UNIQUE NULLS NOT DISTINCT (season, player_uuid, player_name, team_code)
);
CREATE INDEX IF NOT EXISTS player_stat_season ON player_stat (season);

-- Regular-season goalie stats, one row per goalie per team per season (goalkeepers_summary). Starts 2006/07 on shl.se.
CREATE TABLE IF NOT EXISTS goalie_stat (
  id bigserial PRIMARY KEY,
  season text NOT NULL REFERENCES season(name),
  player_uuid text,
  player_name text NOT NULL,
  team_code text NOT NULL,
  gp int, gpi int, svs int, ga int, w int, t int, l int, so int,
  mip_seconds int,                         -- minutes played, in seconds
  valid_ranking boolean NOT NULL DEFAULT false,  -- shl.se's flag: enough ice time to be ranked that season
  UNIQUE NULLS NOT DISTINCT (season, player_uuid, player_name, team_code)
);
CREATE INDEX IF NOT EXISTS goalie_stat_season ON goalie_stat (season);

-- Reference data: every regular season since 1975/76. A new season needs a row here (or an INSERT).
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
ON CONFLICT (name) DO NOTHING;
