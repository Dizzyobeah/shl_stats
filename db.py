import os
import pathlib

import psycopg
from psycopg.rows import dict_row


def connect() -> psycopg.Connection:
    """DATABASE_URL, e.g. postgresql://user:pass@<dokploy-internal-host>:5432/hockey"""
    return psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row, autocommit=True)


def init(conn: psycopg.Connection) -> None:
    conn.execute((pathlib.Path(__file__).parent / "schema.sql").read_text())


def season_rows(conn: psycopg.Connection) -> list[dict]:
    """One row per team per season, oldest first: season, team_id, team_name, rank, state."""
    return conn.execute(
        "SELECT s.season, s.team_id, s.team_name, s.rank, se.state FROM standing s JOIN season se ON se.name = s.season ORDER BY s.season, s.rank"
    ).fetchall()


def player_rows(conn: psycopg.Connection, season: str | None = None) -> list[dict]:
    """Skater stats; all seasons, or only one season when `season` is given."""
    if season:
        return conn.execute("SELECT * FROM player_stat WHERE season = %s", (season,)).fetchall()
    return conn.execute("SELECT * FROM player_stat").fetchall()


def goalie_rows(conn: psycopg.Connection, season: str | None = None) -> list[dict]:
    if season:
        return conn.execute("SELECT * FROM goalie_stat WHERE season = %s", (season,)).fetchall()
    return conn.execute("SELECT * FROM goalie_stat").fetchall()


def active_season(conn: psycopg.Connection) -> str | None:
    row = conn.execute("SELECT name FROM season WHERE state = 'active'").fetchone()
    return row["name"] if row else None
