import streamlit as st

st.set_page_config(page_title="SHL seasons", layout="wide")
st.navigation([
    st.Page("race_page.py", title="Seasons race", icon="🏒", default=True),
    st.Page("titles_page.py", title="League titles", icon="🏆"),
    st.Page("players_page.py", title="Best players", icon="🥅"),
]).run()
