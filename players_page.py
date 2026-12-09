import pandas as pd
import streamlit as st

import db
from counts import careers
from fetch_seasons import refresh_players
from ui import conn


@st.cache_data(ttl=3600)  # the season in progress is re-fetched at most hourly
def refresh() -> None:
    try:
        refresh_players(conn())
    except Exception as e:  # keep showing stored stats if shl.se is unreachable
        print("player refresh failed:", repr(e), flush=True)


refresh()

st.title("Best players ever, by points (TP)")
st.caption("Regular-season career totals across all SHL/Elitserien seasons with recorded stats. Click a column to re-sort. Seasons before the player-id era are matched by name, so namesakes may be combined.")
players = careers(db.player_rows(conn()))
mmss = lambda s: f"{s // 60}:{s % 60:02d}" if s else ""
df = pd.DataFrame({
    "Rank": [p["rank"] for p in players], "Spelare": [p["name"] for p in players], "LAG": [", ".join(p["teams"]) for p in players],
    "GP": [p["gp"] for p in players], "TP": [p["tp"] for p in players], "G": [p["g"] for p in players], "A": [p["a"] for p in players],
    "PIM": [p["pim"] for p in players], "GWG": [p["gwg"] for p in players], "PPG": [p["ppg"] for p in players], "SOG": [p["sog"] for p in players],
    "Hits": [p["hits"] for p in players], "BKS": [p["bks"] for p in players], "+": [p["plus"] for p in players], "-": [p["minus"] for p in players],
    "+/-": [p["plus_minus"] for p in players], "TOI/GP": [mmss(p["toi"]) for p in players], "TPPG": [round(p["tppg"], 2) for p in players],
})
st.dataframe(df.head(500), hide_index=True, width="stretch", height=700,
             column_config={"TPPG": st.column_config.NumberColumn(format="%.2f"), "Spelare": st.column_config.TextColumn(width="medium")})
