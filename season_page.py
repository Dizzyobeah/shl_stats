"""A season's page: the standings (each club linked to its page) and the SM champion. Reads ?league=…&name=<season>."""
import streamlit as st

import ui
from views import SeasonView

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
