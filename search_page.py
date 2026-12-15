"""Search: finds players, clubs and seasons by name (counts.SearchIndex); each hit opens its page in the same window."""
import streamlit as st

import ui
from counts import SearchIndex
from views import search_html

store = ui.store()
st.title("Search")
index = SearchIndex(store.search_players(), store.search_teams(), store.search_seasons(), {v: k for k, v in ui.LEAGUES.items()})
query = st.text_input("Player, team or season", placeholder="e.g. Lindberg, SAIK or 2019/2020", label_visibility="collapsed")
hits = index.find(query)
if hits:
    st.html(search_html(hits, ui.theme()))
elif query.strip():
    st.info("Nothing found.")
