"""The player page: portrait, bio, career totals per stage, season lines and (where the league site has them) the game log.
The data logic is views.PlayerView; this file only draws it. Reads ?league=…&id=<player uuid> (set by the leader tables' Profil links)."""
import streamlit as st

import ui
from models import Goalie, Skater
from views import PlayerView, STAGE


def render() -> None:
    league = st.query_params.get("league", ui.league())
    league = league if league in ui.LEAGUES.values() else ui.league()
    uuid = st.query_params.get("id")
    if not uuid:
        st.info("Open a player from one of the top lists.")
        return
    store = ui.store()
    skaters, goalies = store.season_lines(Skater, league, uuid), store.season_lines(Goalie, league, uuid)
    if not (skaters or goalies):
        st.info("No player with that id.")
        return
    view = PlayerView(store.player(league, uuid), skaters, goalies)
    view.log_rows = store.game_log_rows(view.log_kind, league, uuid)
    left, right = st.columns([1, 4])
    if view.profile.get("photo_url"):
        left.image(view.profile["photo_url"], width=200)
    right.title(view.name)
    right.caption(view.bio())
    for stage in ("regular", "playoffs"):
        df = view.career(stage)
        if not df.empty and df["GP"].notna().any():
            st.subheader(f"{STAGE[stage]} career")
            st.dataframe(df, hide_index=True, width="stretch")
    st.subheader("Seasons")
    st.html(view.seasons_html(ui.theme(), league, store.club_ids(league)))  # st.html, so the club links open in this window
    if view.log_rows:
        season = st.selectbox("Game log", view.seasons_list())
        st.dataframe(view.game_log(season), hide_index=True, width="stretch", height=600)
