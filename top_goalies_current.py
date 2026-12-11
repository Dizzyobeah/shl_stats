import streamlit as st

import db
from leaders import guard, goalies, show
from ui import conn, league, NAMES

key = league()
st.title(f"Top goalies, current season (by SVS%): {NAMES[key]}")
guard(key)
season = db.active_season(conn(), key)
if key == "shl":
    st.caption(f"Regular-season totals for {season}. Ranked by SVS% among goalies with enough ice time; others listed after, unranked. Updated daily.")
else:
    st.caption(f"Regular-season totals for {season}. Ranked by SVS% among goalies with at least 10 games in game; others listed after, unranked. "
               "SDHL has no official ranking flag, so 10 games stands in for shl.se's rule. MIP and GAA are blank (no minutes in SDHL's feed). Updated daily.")
show(goalies(key, season))
