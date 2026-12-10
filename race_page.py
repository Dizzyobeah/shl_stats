import json
import pathlib

import streamlit as st

import db
from counts import load_seasons, race, team_assets
from ui import conn, fit_iframe, ready


@st.cache_data(ttl=3600)  # the importer container refreshes the database daily
def page() -> str:
    data = race(load_seasons(db.season_rows(conn())))
    for tid, a in team_assets(conn()).items():
        data["teams"][tid] |= a
    html = (pathlib.Path(__file__).parent / "race.html").read_text().replace("__DATA__", json.dumps(data).replace("</", "<\\/"))
    return html


st.title("Seasons in Elitserien/SHL, 1975/76 → now")
if not ready():
    st.info("Loading the data for the first time, this takes a few minutes. Reload the page then.")
    st.stop()
fit_iframe()
st.caption("Updated daily.")
st.iframe(page(), height=600)
