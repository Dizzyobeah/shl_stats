import streamlit as st

import db
from leaders import STAGE, guard, show, skaters
from ui import NAMES, conn, league, stage

key, stg = league(), stage()
st.title(f"Top players, current season (by TP): {NAMES[key]}{', playoffs' if stg == 'playoffs' else ''}")
guard(key)
season = db.active_season(conn(), key)
st.caption(f"{STAGE[stg]} totals for {season}. Updated daily. Click a column to re-sort."
           + (" SDHL has no time-on-ice, hit or blocked-shot data, so those columns are blank." if key == "sdhl" else ""))
show(skaters(key, season, stg))
