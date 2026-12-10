import streamlit as st

from leaders import guard, show, skaters

st.title("Top players, all time (by TP)")
guard()
st.caption("Regular-season career totals across all SHL/Elitserien seasons with recorded stats. Updated daily. Click a column to re-sort. Seasons before the player-id era are matched by name, so namesakes may be combined.")
show(skaters(None))
