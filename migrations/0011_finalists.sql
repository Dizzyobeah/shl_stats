-- Each season's beaten finalist is stored with its champion (season.finalist_id), so a club's SM gold and finals are counted from
-- our own results, not the league site's club-page text. Closed finals are looked up again once; the refresh is queued to do it.
ALTER TABLE season ADD COLUMN IF NOT EXISTS finalist_id text;
DELETE FROM loaded WHERE step = 'champion';
DELETE FROM import_state WHERE key LIKE 'refresh:%';
