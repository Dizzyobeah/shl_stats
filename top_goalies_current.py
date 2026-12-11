import streamlit as st

import db
from leaders import GOALIE_RULE, STAGE, goalies, guard, show
from ui import NAMES, conn, league, stage

key, stg = league(), stage()
st.title(f"Top goalies, current season (by SVS%): {NAMES[key]}{', playoffs' if stg == 'playoffs' else ''}")
guard(key)
season = db.active_season(conn(), key)
st.caption(f"{STAGE[stg]} totals for {season}. {GOALIE_RULE[key]} Updated daily.")
show(goalies(key, season, stg))
