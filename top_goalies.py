import streamlit as st

from leaders import guard, goalies, show

st.title("Top goalies, all time (by SVS%)")
guard()
st.caption("Regular-season career totals. Ranked by SVS% among goalies with enough ice time (shl.se rule); others listed after, unranked. shl.se has goalie statistics from 2006/07 onward only, so earlier seasons are not included. Updated daily.")
show(goalies(None))
