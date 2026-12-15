"""The four top players/goalies pages share one renderer; a LeaderSpec says which page it is."""
import streamlit as st

import ui
from counts import GoalieBook, SkaterBook
from views import LeaderSpec

LOADING = "Loading the data for the first time, this takes a few minutes. Reload the page then."


class LeaderPage:
    def __init__(self, spec: LeaderSpec) -> None:
        self.spec = spec

    def careers(self, league: str, season: str | None, stage: str) -> list:
        store = ui.store()
        if self.spec.kind == "players":
            return SkaterBook(store.player_rows(league, season, stage)).careers()
        return GoalieBook(store.goalie_rows(league, season, stage)).careers()

    def render(self) -> None:
        league, stage = ui.league(), ui.stage()
        st.title(self.spec.title(league, stage))
        if not ui.ready(league):
            st.info(LOADING)
            st.stop()
        season = ui.store().active_season(league) if self.spec.current else None
        st.caption(self.spec.caption(league, stage, season))
        careers = self.careers(league, season, stage)[:500]
        if not careers:
            st.info("No games recorded yet.")
            return
        # st.html, not an iframe: the name links must open in this window, and an iframe's sandbox blocks that.
        store = ui.store()
        st.html(self.spec.table(careers, league, store.photos(league), store.club_ids(league)).html(ui.theme()), unsafe_allow_javascript=True)
