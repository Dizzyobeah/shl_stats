-- HockeyAllsvenskan's series were read too narrowly: playoffs only from 2020/21 (older names differ), no player rows for 2005/06-2007/08
-- (older column layout) and only the games of a day's first row since 2018/19 (date printed once per day). Every season's series menu is
-- stored now (swe_series). Read them again: forget the Swehockey ids (the daily run finds them and the series lists) and the loaded marks.
UPDATE season SET swe_regular = NULL WHERE league = 'hockeyallsvenskan';
DELETE FROM loaded WHERE league = 'hockeyallsvenskan';
-- The other Swehockey-only leagues lose only their games (the schedule parser dropped the later games of a day).
DELETE FROM loaded WHERE step = 'games' AND league IN ('hockeyettan_norra', 'hockeyettan_sodra', 'ndhl_norra', 'ndhl_sodra', 'u19_norra', 'u19_sodra');
DELETE FROM import_state WHERE key LIKE 'refresh:%';  -- the leagues' refreshes come due again
