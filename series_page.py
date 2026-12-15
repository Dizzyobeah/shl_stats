"""The menu tree of a Swehockey-only league: every season's series (regular season, playoffs, finals, qualification, play out)."""
import streamlit as st

import ui
from models import SWE_LEAGUES
from views import SeriesTree

league = ui.league()
if league not in SWE_LEAGUES:
    st.info("Only the leagues that come from stats.swehockey.se (HockeyAllsvenskan, Hockeyettan, NDHL, U19 Dam) have a series menu here.")
    st.stop()
store = ui.store()
st.title(f"{SWE_LEAGUES[league].label}: series per season")
st.caption("The menu of series on stats.swehockey.se for each season. 'Read as' marks the series the app shows as the regular season and the playoffs.")
read = {}
for s in store.seasons(league):
    read |= {s[col]: label for col, label in (("swe_regular", "regular season"), ("swe_playoff", "playoffs")) if s[col]}
st.html(SeriesTree(store.swe_series(league), read).html(ui.theme()))
