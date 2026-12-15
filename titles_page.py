import streamlit as st

from counts import Title
from models import SWE_LEAGUES
from ui import fit_iframe, league, ready, store, theme
from views import TitleChart

key = league()
st.title("League titles")
if not ready(key):
    st.info("Loading the data for the first time, this takes a few minutes. Reload the page then.")
    st.stop()
kinds = ["Regular-season winners"] if key in SWE_LEAGUES else ["SM champions", "Regular-season winners"]  # only the SM leagues have an SM final
kind = st.segmented_control("Count", kinds, default=kinds[0], label_visibility="collapsed")
by_table = kind == "Regular-season winners"
board = Title.board(store().season_rows(key) if by_table else store().champion_rows(key))
if not board:
    st.info("No titles recorded yet.")
    st.stop()
st.caption({"SHL": "Winners of the SM final (from shl.se's playoff games; 2019/20 had no playoffs). Updated daily.",
            "SDHL": "Winners of the SM final, from 2011/12 (from stats.swehockey.se; the 2019/20 final was stopped). Updated daily.",
            "table": "Ranked 1st when the regular season ended (season in progress excluded). Updated daily."}
           ["table" if by_table else key.upper()])
fit_iframe()
st.iframe(TitleChart(board, store().team_assets(), theme()).html(), height=600)
