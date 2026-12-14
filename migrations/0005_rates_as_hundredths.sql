-- Rates were numeric (GAA, SVS%, team percentages and per-game averages). They are whole hundredths now, so every stored value is
-- INT64: 91.53 becomes 9153. The values are converted in place, nothing is fetched again. The code divides by 100 to show them.
ALTER TABLE goalie_game ALTER COLUMN gaa TYPE bigint USING round(gaa * 100)::bigint;
ALTER TABLE goalie_game ALTER COLUMN svs_pct TYPE bigint USING round(svs_pct * 100)::bigint;
ALTER TABLE team_stat ALTER COLUMN se_pct TYPE bigint USING round(se_pct * 100)::bigint;
ALTER TABLE team_stat ALTER COLUMN svs_pct TYPE bigint USING round(svs_pct * 100)::bigint;
ALTER TABLE team_stat ALTER COLUMN pp_pct TYPE bigint USING round(pp_pct * 100)::bigint;
ALTER TABLE team_stat ALTER COLUMN fo_pct TYPE bigint USING round(fo_pct * 100)::bigint;
ALTER TABLE team_stat ALTER COLUMN pk_pct TYPE bigint USING round(pk_pct * 100)::bigint;
ALTER TABLE team_stat ALTER COLUMN gpg TYPE bigint USING round(gpg * 100)::bigint;
ALTER TABLE team_stat ALTER COLUMN gapg TYPE bigint USING round(gapg * 100)::bigint;
