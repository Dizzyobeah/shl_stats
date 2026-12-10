import streamlit as st

import db
from leaders import guard, show, skaters
from ui import conn

st.title("Top players, current season (by TP)")
guard()
season = db.active_season(conn())
st.caption(f"Regular-season totals for {season}. Updated daily. Click a column to re-sort.")
show(skaters(season))
