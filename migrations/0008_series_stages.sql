-- HockeyAllsvenskan's other series are read too: each final, direct qualification (and the play-off for it), play-out and
-- qualification series of a season is a stage of its own (models.extra_series), so the stage CHECKs list them. A closed season's new
-- stages are not loaded yet, so they are fetched once; the refresh is queued again so they are read straight after the start.
ALTER TABLE player_stat DROP CONSTRAINT player_stat_stage_check,
  ADD CONSTRAINT player_stat_stage_check CHECK (stage IN ('regular', 'playoffs', 'final', 'direktkval', 'direktkval_playoff', 'playout', 'qualification'));
ALTER TABLE goalie_stat DROP CONSTRAINT goalie_stat_stage_check,
  ADD CONSTRAINT goalie_stat_stage_check CHECK (stage IN ('regular', 'playoffs', 'final', 'direktkval', 'direktkval_playoff', 'playout', 'qualification'));
ALTER TABLE game DROP CONSTRAINT game_stage_check,
  ADD CONSTRAINT game_stage_check CHECK (stage IN ('regular', 'playoffs', 'final', 'direktkval', 'direktkval_playoff', 'playout', 'qualification'));
ALTER TABLE loaded DROP CONSTRAINT loaded_stage_check,
  ADD CONSTRAINT loaded_stage_check CHECK (stage IN ('regular', 'playoffs', 'final', 'direktkval', 'direktkval_playoff', 'playout', 'qualification'));
DELETE FROM import_state WHERE key = 'refresh:hockeyallsvenskan';
