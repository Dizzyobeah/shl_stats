import streamlit as st

from leaders import guard, show, skaters
from ui import league, NAMES

key = league()
st.title(f"Top players, all time (by TP): {NAMES[key]}")
guard(key)
st.caption("Regular-season career totals across all seasons with recorded stats. Updated daily. Click a column to re-sort. "
           "Seasons before the player-id era are matched by name, so namesakes may be combined."
           + (" SDHL has no time-on-ice data, so TOI/GP is blank." if key == "sdhl" else ""))
show(skaters(key, None))
