import streamlit as st

import ui
from views import TeamGames

league = ui.league()
st.title("Team games")
store = ui.store()
if not ui.ready(league):
    st.info("Loading the data for the first time, this takes a few minutes. Reload the page then.")
    st.stop()
seasons = store.game_seasons(league)
if not seasons:
    st.info("No games stored yet.")
    st.stop()
season = st.selectbox("Season", seasons)
teams = store.league_teams(league, season)
team = st.selectbox("Team", sorted(teams, key=teams.get), format_func=teams.get)
games = store.team_games(league, season, team)
frame = TeamGames(games, team, teams).frame()
st.caption(f"{len(frame)} games. H/B = home/away; OTW/OTL = decided in overtime, SOW/SOL on penalty shots.")
st.dataframe(frame, hide_index=True, width="stretch", height=700)
