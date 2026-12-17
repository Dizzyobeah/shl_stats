-- NDHL's skaters were never read (a 12-column layout the parser did not know) and its playoffs and qualifiers, and U19 Dam's cups, are new:
-- fetch the closed seasons again and refresh straight after the start.
DELETE FROM loaded WHERE league IN ('ndhl', 'ndhl_norra', 'ndhl_sodra', 'u19', 'u19_norra', 'u19_sodra');
DELETE FROM import_state WHERE key IN ('refresh:ndhl', 'refresh:ndhl_norra', 'refresh:ndhl_sodra', 'refresh:u19', 'refresh:u19_norra', 'refresh:u19_sodra');
