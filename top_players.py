import streamlit as st

from leaders import STAGE, guard, show, skaters
from ui import NAMES, league, stage

key, stg = league(), stage()
st.title(f"Top players, all time (by TP): {NAMES[key]}{', playoffs' if stg == 'playoffs' else ''}")
guard(key)
st.caption(f"{STAGE[stg]} career totals across all seasons with recorded stats. Updated daily. Click a column to re-sort. "
           "Seasons before the player-id era are matched by name, so namesakes may be combined."
           + (" SDHL has no time-on-ice, hit or blocked-shot data, so those columns are blank; seasons before 2016/17 come partly "
              "from stats.swehockey.se." if key == "sdhl" else ""))
show(skaters(key, None, stg))
