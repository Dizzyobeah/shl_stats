"""A season's page: the standings (each club linked to its page) and the SM champion. Reads ?league=…&name=<season>."""
import streamlit as st

import ui
from models import SWE_LEAGUES
from views import SeasonView, SeriesTree

league = st.query_params.get("league", ui.league())
league = league if league in ui.LEAGUES.values() else ui.league()
name = st.query_params.get("name")
store = ui.store()
if not name:
    st.info("Open a season from the search.")
    st.stop()
standings = store.season_standings(league, name)
if not standings:
    st.info("No standings for that season.")
    st.stop()
view = SeasonView(league, name, standings, store.season_champion(league, name))
st.title(f"Season {name}")
st.caption(view.champion_line())
st.html(view.standings_html(ui.theme()))
if league in SWE_LEAGUES:  # the season's menu on stats.swehockey.se, and which series are read
    seasons = {s["name"]: s for s in store.seasons(league)}
    read = {seasons[name][col]: label for col, label in (("swe_regular", "regular season"), ("swe_playoff", "playoffs")) if seasons.get(name) and seasons[name][col]}
    tree = SeriesTree(store.swe_series(league, name), read).html(ui.theme())
    if tree:
        st.subheader("Series of the season")
        st.html(tree)
