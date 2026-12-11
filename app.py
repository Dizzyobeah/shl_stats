import streamlit as st

st.set_page_config(page_title="Hockey stats: SHL and SDHL", layout="wide")
# The league choice is kept in session state; every page reads it through ui.league().
st.sidebar.selectbox("League", ["SHL", "SDHL"], key="league_label")
st.navigation([
    st.Page("race_page.py", title="Seasons race", icon="🏒", default=True),
    st.Page("titles_page.py", title="League titles", icon="🏆"),
    st.Page("top_players.py", title="Top players", icon="🥅"),
    st.Page("top_players_current.py", title="Top players (current season)", icon="🥅"),
    st.Page("top_goalies.py", title="Top goalies", icon="🧤"),
    st.Page("top_goalies_current.py", title="Top goalies (current season)", icon="🧤"),
]).run()
