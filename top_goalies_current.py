import streamlit as st

import db
from leaders import guard, goalies, show
from ui import conn

st.title("Top goalies, current season (by SVS%)")
guard()
season = db.active_season(conn())
st.caption(f"Regular-season totals for {season}. Ranked by SVS% among goalies with enough ice time; others listed after, unranked. Updated daily.")
show(goalies(season))
