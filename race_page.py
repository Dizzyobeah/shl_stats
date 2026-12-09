import json
import pathlib

import streamlit as st

import db
from counts import load_seasons, race, team_assets
from fetch_seasons import discover_seasons, refresh_active
from ui import conn, fit_iframe


@st.cache_data(ttl=3600)  # the live season is refetched into the database at most hourly
def page() -> tuple[str, bool]:
    discover_seasons(conn())  # a new season shows up without a redeploy
    live = refresh_active(conn())
    data = race(load_seasons(db.season_rows(conn())))
    for tid, a in team_assets(conn()).items():
        data["teams"][tid] |= a
    html = (pathlib.Path(__file__).parent / "race.html").read_text().replace("__DATA__", json.dumps(data).replace("</", "<\\/"))
    return html, bool(live)


st.title("Seasons in Elitserien/SHL, 1975/76 → now")
html, is_live = page()
fit_iframe()
st.caption("Current season is live (hourly refresh)." if is_live else "⚠ Live fetch failed; showing saved data.")
st.iframe(html, height=600)
