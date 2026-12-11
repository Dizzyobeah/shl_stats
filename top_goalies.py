import streamlit as st

from leaders import GOALIE_RULE, STAGE, goalies, guard, show
from ui import NAMES, league, stage

key, stg = league(), stage()
st.title(f"Top goalies, all time (by SVS%): {NAMES[key]}{', playoffs' if stg == 'playoffs' else ''}")
guard(key)
start = {"shl": "2000/01 (shl.se from 2006/07, stats.swehockey.se before that)",
         "sdhl": "2011/12 (sdhl.se from 2016/17, stats.swehockey.se before that and for every season's minutes)"}
st.caption(f"{STAGE[stg]} career totals. {GOALIE_RULE[key]} Goalie statistics start in {start[key]}. Updated daily.")
show(goalies(key, None, stg))
