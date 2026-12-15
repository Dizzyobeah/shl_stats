import streamlit as st

from ui import LEAGUES, style
from views import league_label

st.set_page_config(page_title="Hockey stats: " + ", ".join(LEAGUES), layout="wide")
style()
# The choices are kept in session state; pages read them through ui.league() and ui.stage().
# A link that names a league (?league=sdhl on the player, team and season pages) moves the sidebar to it, once per link, so the menu
# matches the page; choosing another league afterwards still works.
linked = league_label(st.query_params.get("league"), LEAGUES)
if linked and st.session_state.get("linked_league") != st.query_params.get("league"):
    st.session_state["league_label"], st.session_state["linked_league"] = linked, st.query_params.get("league")
st.sidebar.selectbox("League", list(LEAGUES), key="league_label")
st.sidebar.selectbox("Games", ["Regular season", "Playoffs"], key="stage_label", help="Used by the top players and goalies pages")
st.navigation([
    st.Page("race_page.py", title="Home", icon="🏠", default=True),  # the home button: first in the menu, also the start page
    st.Page("titles_page.py", title="League titles", icon="🏆"),
    st.Page("top_players.py", title="Top players", icon="🥅"),
    st.Page("top_players_current.py", title="Top players (current season)", icon="🥅"),
    st.Page("top_goalies.py", title="Top goalies", icon="🧤"),
    st.Page("top_goalies_current.py", title="Top goalies (current season)", icon="🧤"),
    st.Page("team_games_page.py", title="Team games", icon="📅"),
    st.Page("series_page.py", title="Series menu", icon="🌳"),
    st.Page("search_page.py", title="Search", icon="🔎"),
    st.Page("player_page.py", title="Player", url_path="player", visibility="hidden"),
    st.Page("team_page.py", title="Team", url_path="team", visibility="hidden"),
    st.Page("season_page.py", title="Season", url_path="season", visibility="hidden"),
]).run()
