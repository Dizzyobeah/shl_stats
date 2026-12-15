import json
import pathlib

import streamlit as st

from counts import Race
from ui import fit_iframe, league, ready, store, theme_name
from models import SWE_LEAGUES
from views import Theme

TITLE = {"shl": "Elitserien/SHL, 1975/76 → now", "sdhl": "SDHL (Riksserien until 2016), 2011/12 → now"} | {k: lg.heading for k, lg in SWE_LEAGUES.items()}
TEMPLATE = pathlib.Path(__file__).parent / "race.html"


@st.cache_data(ttl=3600)  # the importer container refreshes the database daily
def page(league_key: str, theme_name: str) -> str:
    data = Race.from_rows(store().season_rows(league_key)).to_dict(store().team_assets())
    return TEMPLATE.read_text().replace("__THEME__", Theme.named(theme_name).css()).replace("__DATA__", json.dumps(data).replace("</", "<\\/"))


key = league()
st.title(f"Seasons in {TITLE[key]}")
if not ready(key):
    st.info("Loading the data for the first time, this takes a few minutes. Reload the page then.")
    st.stop()
fit_iframe()
st.caption("Updated daily.")
st.iframe(page(key, theme_name()), height=600)
