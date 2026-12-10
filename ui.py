import psycopg
import streamlit as st

import db


@st.cache_resource
def conn():
    return db.connect()  # the importer container creates the schema


def ready() -> bool:
    """True once the importer has created the tables and stored at least one standing."""
    try:
        return bool(conn().execute("SELECT EXISTS (SELECT 1 FROM standing) AS e").fetchone()["e"])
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
