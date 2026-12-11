import json
import pathlib

import streamlit as st

import db
from counts import load_seasons, race, team_assets
from ui import conn, fit_iframe, league, ready, theme, theme_css

TITLE = {"shl": "Elitserien/SHL, 1975/76 → now", "sdhl": "SDHL (Riksserien until 2016), 2011/12 → now"}


@st.cache_data(ttl=3600)  # the importer container refreshes the database daily
def page(league_key: str, theme_name: str) -> str:
    data = race(load_seasons(db.season_rows(conn(), league_key)))
    assets = team_assets(conn())
    for tid in data["teams"]:  # only this league's teams; the logos table holds every league's clubs
        data["teams"][tid] |= assets.get(tid, {})
    html = (pathlib.Path(__file__).parent / "race.html").read_text().replace("__THEME__", theme_css()).replace("__DATA__", json.dumps(data).replace("</", "<\\/"))
    return html


key = league()
st.title(f"Seasons in {TITLE[key]}")
if not ready(key):
    st.info("Loading the data for the first time, this takes a few minutes. Reload the page then.")
    st.stop()
fit_iframe()
st.caption("Updated daily.")
st.iframe(page(key, theme()), height=600)
