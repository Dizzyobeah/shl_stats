"""A club's page: the club's own facts (from its league-site page, with a "Till lagsidan" link), its totals and standing per season,
the seasons it won, and its players per season (each season expandable).
The data logic is views.TeamView; this file only draws it. Reads ?league=…&id=<team id> (set by the search and the season standings), optional &season=…."""
import streamlit as st

import ui
from views import TeamView

league = st.query_params.get("league", ui.league())
league = league if league in ui.LEAGUES.values() else ui.league()
team_id = st.query_params.get("id")
store = ui.store()
if not team_id:
    st.info("Open a club from the search or a season's standings.")
    st.stop()
names = store.league_teams(league)
if team_id not in names:
    st.info("No club with that id.")
    st.stop()
uuid = store.team_uuid(team_id)
seasons = store.roster_seasons(league, uuid) if uuid else []
view = TeamView(league, team_id, uuid, store.team_seasons(league, uuid) if uuid else [], store.team_standings(league, team_id),
                store.champion_seasons(league, team_id), {s: store.roster(league, s, uuid) for s in seasons},
                club=store.club_info(league, uuid) if uuid else None)
st.title(names[team_id])
won = view.titles()
st.caption(f"SM champions {len(won)}x" + (f": {', '.join(won)}" if won else ""))
st.html(view.club_html(ui.theme()))
picked = st.query_params.get("season")  # set by the team links in the leader tables: that season's players come first
if picked in seasons:
    st.subheader(f"Players, {picked}")
    st.html(view.roster_html(picked, ui.theme()))
st.subheader("Seasons")
st.dataframe(view.stats_frame(), hide_index=True, width="stretch")
active = store.active_season(league)
if active and active in seasons:
    st.subheader(f"Current players, {active}")
    st.html(view.roster_html(active, ui.theme()))
st.subheader("Players per season")
for season in view.roster_seasons():
    with st.expander(season, expanded=False):
        st.html(view.roster_html(season, ui.theme()))
