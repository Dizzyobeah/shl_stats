import streamlit as st

import db
from models import SERIES_KIND_LABEL, SWE_LEAGUES
from views import Theme


LEAGUES = {"SHL": "shl", "SDHL": "sdhl"} | {lg.label: lg.key for lg in SWE_LEAGUES.values()}  # label shown in the sidebar -> league key in the database


@st.cache_resource
def store() -> db.Store:
    return db.Store(db.connect())  # the importer container creates the schema


def league() -> str:
    """The league chosen in the sidebar (app.py). Every page reads this, so the choice applies everywhere."""
    return LEAGUES[st.session_state.get("league_label", "SHL")]


# label in the sidebar -> stage in the database: the regular season, the playoffs, and the series read as stages of their own (models.extra_series)
STAGES = {"Regular season": "regular", "Playoffs": "playoffs"} | {SERIES_KIND_LABEL[k]: k for k in ("final", "direktkval", "direktkval_playoff", "playout", "qualification")}


def stage() -> str:
    """The stage chosen in the sidebar (regular season, playoffs or another series); the top players and goalies pages read it."""
    return STAGES[st.session_state.get("stage_label", "Regular season")]


def theme_name() -> str:
    """'light' or 'dark': what the user picked in Streamlit's Settings menu (or the system setting)."""
    return "dark" if st.context.theme.type == "dark" else "light"


def theme() -> Theme:
    """The matching design tokens, for the chart iframes."""
    return Theme.named(theme_name())


def html(body: str, **kwargs) -> None:
    """st.html, but nothing for an empty body: Streamlit raises "The body parameter is required" on "" (a club with no stored page, a season with no rows)."""
    if body:
        st.html(body, **kwargs)


def ready(league_key: str) -> bool:
    return store().ready(league_key)


def style():
    """Design-system touches Streamlit's theme options cannot express: pill buttons, ss01/ss02 headings, snug body text."""
    st.markdown(
        """<style>
        h1,h2,h3 {font-feature-settings: "ss01","ss02"}
        .stApp {letter-spacing: -0.01em}
        button, [data-baseweb="select"] > div {border-radius: 100px !important}
        [data-testid="stDataFrame"] {border-radius: 16px; overflow: hidden}
        [data-testid="stAlert"] {border-radius: 16px}
        </style>""",
        unsafe_allow_html=True,
    )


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
