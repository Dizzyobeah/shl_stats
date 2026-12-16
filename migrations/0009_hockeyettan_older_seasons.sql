-- Hockeyettan is one league reading Norra and Södra together, now from 2014/15 in the seasons that have both groups (the groups stay
-- as legacy leagues under it). Refresh it straight after the start, which finds the older seasons.
DELETE FROM import_state WHERE key = 'refresh:hockeyettan';
