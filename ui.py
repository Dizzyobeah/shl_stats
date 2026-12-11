import psycopg
import streamlit as st

import db


LEAGUES = {"SHL": "shl", "SDHL": "sdhl"}  # label shown in the sidebar -> league key in the database
NAMES = {"shl": "SHL (Elitserien, men)", "sdhl": "SDHL (women)"}


@st.cache_resource
def conn():
    return db.connect()  # the importer container creates the schema


def league() -> str:
    """The league chosen in the sidebar (app.py). Every page reads this, so the choice applies everywhere."""
    return LEAGUES[st.session_state.get("league_label", "SHL")]


STAGES = {"Regular season": "regular", "Playoffs": "playoffs"}  # label in the sidebar -> stage in the database


def stage() -> str:
    """Regular season or playoffs, chosen in the sidebar; the top players and goalies pages read it."""
    return STAGES[st.session_state.get("stage_label", "Regular season")]


def ready(league_key: str) -> bool:
    """True once the importer has stored at least one standing for this league."""
    try:
        return bool(conn().execute("SELECT EXISTS (SELECT 1 FROM standing WHERE league = %s) AS e", (league_key,)).fetchone()["e"])
    except psycopg.errors.UndefinedTable:
        return False


def fit_iframe():
    """Make the chart iframe fill the window below the title; tighter chrome on phones (narrow viewports)."""
    st.markdown(
        """<style>
        .stMainBlockContainer {padding-top: 2.5rem !important; padding-bottom: 0.5rem !important}
        [data-testid="stElementContainer"]:has(iframe) {height: calc(100vh - 200px) !important; flex-basis: auto !important; min-height: 300px}
        iframe {height: 100% !important}
        @media (max-width: 640px) {
          .stMainBlockContainer {padding: 4rem 0.5rem 0.25rem !important}
          h1 {font-size: 1.3rem !important; line-height: 1.2 !important; padding: 0 !important}
          [data-testid="stElementContainer"]:has(iframe) {height: calc(100vh - 190px) !important}
        }
        </style>""",
        unsafe_allow_html=True,
    )
