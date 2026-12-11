import streamlit as st

import db
from leaders import guard, show, skaters
from ui import conn, league, NAMES

key = league()
st.title(f"Top players, current season (by TP): {NAMES[key]}")
guard(key)
season = db.active_season(conn(), key)
st.caption(f"Regular-season totals for {season}. Updated daily. Click a column to re-sort."
           + (" SDHL has no time-on-ice data, so TOI/GP is blank." if key == "sdhl" else ""))
show(skaters(key, season))
