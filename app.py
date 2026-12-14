import streamlit as st

from ui import style

st.set_page_config(page_title="Hockey stats: SHL and SDHL", layout="wide")
style()
# The choices are kept in session state; pages read them through ui.league() and ui.stage().
st.sidebar.selectbox("League", ["SHL", "SDHL"], key="league_label")
st.sidebar.selectbox("Games", ["Regular season", "Playoffs"], key="stage_label", help="Used by the top players and goalies pages")
st.navigation([
    st.Page("race_page.py", title="Seasons race", icon="🏒", default=True),
    st.Page("titles_page.py", title="League titles", icon="🏆"),
    st.Page("top_players.py", title="Top players", icon="🥅"),
    st.Page("top_players_current.py", title="Top players (current season)", icon="🥅"),
    st.Page("top_goalies.py", title="Top goalies", icon="🧤"),
    st.Page("top_goalies_current.py", title="Top goalies (current season)", icon="🧤"),
    st.Page("team_games_page.py", title="Team games", icon="📅"),
    st.Page("search_page.py", title="Search", icon="🔎"),
    st.Page("player_page.py", title="Player", url_path="player", visibility="hidden"),
    st.Page("team_page.py", title="Team", url_path="team", visibility="hidden"),
    st.Page("season_page.py", title="Season", url_path="season", visibility="hidden"),
]).run()
