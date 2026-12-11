import streamlit as st

from leaders import guard, goalies, show
from ui import league, NAMES

key = league()
st.title(f"Top goalies, all time (by SVS%): {NAMES[key]}")
guard(key)
if key == "shl":
    st.caption("Regular-season career totals. Ranked by SVS% among goalies with enough ice time (shl.se rule); others listed after, unranked. "
               "shl.se has goalie statistics from 2006/07 onward only, so earlier seasons are not included. Updated daily.")
else:
    st.caption("Regular-season career totals. Ranked by SVS% among goalies with at least 10 games in game; others listed after, unranked. "
               "SDHL has no official ranking flag, so 10 games stands in for shl.se's rule (the smallest count shl.se ever flagged). "
               "SDHL's feed has no minutes-played figure, so MIP and GAA are blank. SDHL goalie statistics start in 2016/17. Updated daily.")
show(goalies(key, None))
