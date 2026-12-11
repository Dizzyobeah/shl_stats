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


# Design tokens for the chart iframes (they cannot see Streamlit's theme); same values as .streamlit/config.toml.
# ink/on_ink = the black (white in dark mode) marketing pill button, hair = 1px dividers, mute = quiet text.
TOKENS = {
    "light": dict(bg="#ffffff", surface="#f1f4f7", fg="#0a1317", mute="#5d6c7b", hair="#ced0d4", ink="#0a1317", on_ink="#ffffff", accent="#0064e0"),
    "dark": dict(bg="#0a1317", surface="#141f26", fg="#f1f4f7", mute="#8595a4", hair="#27343d", ink="#ffffff", on_ink="#0a1317", accent="#4599ff"),
}


def theme() -> str:
    """'light' or 'dark': what the user picked in Streamlit's Settings menu (or the system setting)."""
    return "dark" if st.context.theme.type == "dark" else "light"


def theme_css() -> str:
    """:root custom properties for the chart iframes, plus the shared font stack."""
    v = "".join(f"--{k.replace('_', '-')}:{c};" for k, c in TOKENS[theme()].items())
    return f":root{{{v}}}body{{font-family:{FONT}}}"


FONT = '"Optimistic VF",Montserrat,Helvetica,Arial,"Noto Sans",sans-serif'


def ready(league_key: str) -> bool:
    """True once the importer has stored at least one standing for this league."""
    try:
        return bool(conn().execute("SELECT EXISTS (SELECT 1 FROM standing WHERE league = %s) AS e", (league_key,)).fetchone()["e"])
    except psycopg.errors.UndefinedTable:
        return False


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
