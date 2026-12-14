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
        df = self.spec.table(self.careers(league, season, stage), league, ui.store().photos(league)).frame()
        if df.empty:
            st.info("No games recorded yet.")
            return
        st.dataframe(df.head(500), hide_index=True, width="stretch", height=700, column_config={
            "Spelare": st.column_config.TextColumn(width="medium"), "Foto": st.column_config.ImageColumn(width="small"),
            "Profil": st.column_config.LinkColumn(display_text="Öppna", width="small")})
