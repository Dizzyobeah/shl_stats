-- Databases loaded before these tables existed: a closed season's stage that already has rows counts as loaded. Runs once.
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
