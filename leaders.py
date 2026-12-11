"""Shared tables for the Top players and Top goalies pages."""
import pandas as pd
import streamlit as st

import db
from counts import careers, goalie_careers
from ui import conn, ready

LOADING = "Loading the data for the first time, this takes a few minutes. Reload the page then."
mmss = lambda s: f"{s // 60}:{s % 60:02d}" if s else ""


def guard(league_key: str) -> None:
    if not ready(league_key):
        st.info(LOADING)
        st.stop()


def skaters(league_key: str, season: str | None) -> pd.DataFrame:
    p = careers(db.player_rows(conn(), league_key, season))
    return pd.DataFrame({
        "Rank": [x["rank"] for x in p], "Spelare": [x["name"] for x in p], "LAG": [", ".join(x["teams"]) for x in p],
        "GP": [x["gp"] for x in p], "TP": [x["tp"] for x in p], "G": [x["g"] for x in p], "A": [x["a"] for x in p],
        "PIM": [x["pim"] for x in p], "GWG": [x["gwg"] for x in p], "PPG": [x["ppg"] for x in p], "SOG": [x["sog"] for x in p],
        "Hits": [x["hits"] for x in p], "BKS": [x["bks"] for x in p], "+": [x["plus"] for x in p], "-": [x["minus"] for x in p],
        "+/-": [x["plus_minus"] for x in p], "TOI/GP": [mmss(x["toi"]) for x in p], "TPPG": [round(x["tppg"], 2) for x in p],
    })


def goalies(league_key: str, season: str | None) -> pd.DataFrame:
    g = goalie_careers(db.goalie_rows(conn(), league_key, season))
    return pd.DataFrame({
        "Rank": [x["rank"] for x in g], "Spelare": [x["name"] for x in g], "LAG": [", ".join(x["teams"]) for x in g],
        "GP": [x["gp"] for x in g], "GPI": [x["gpi"] for x in g], "SVS": [x["svs"] for x in g],
        "SVS%": [round(x["svs_pct"], 2) if x["svs_pct"] is not None else None for x in g],
        "GA": [x["ga"] for x in g], "GAA": [round(x["gaa"], 2) if x["gaa"] is not None else None for x in g],
        "W": [x["w"] for x in g], "T": [x["t"] for x in g], "L": [x["l"] for x in g], "SO": [x["so"] for x in g],
        "MIP": [mmss(x["mip_seconds"]) for x in g],
    })


def show(df: pd.DataFrame) -> None:
    st.dataframe(df.head(500), hide_index=True, width="stretch", height=700,
                 column_config={"Spelare": st.column_config.TextColumn(width="medium")})
