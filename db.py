import os
import pathlib

import psycopg
from psycopg.rows import dict_row


def connect() -> psycopg.Connection:
    """DATABASE_URL, e.g. postgresql://user:pass@<dokploy-internal-host>:5432/hockey"""
    return psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row, autocommit=True)


def init(conn: psycopg.Connection) -> None:
    conn.execute((pathlib.Path(__file__).parent / "schema.sql").read_text())


def season_rows(conn: psycopg.Connection, league: str) -> list[dict]:
    """One row per team per season of one league, oldest first: season, team_id, team_name, rank, state."""
    return conn.execute(
        """SELECT s.season, s.team_id, s.team_name, s.rank, se.state FROM standing s
           JOIN season se ON se.league = s.league AND se.name = s.season
           WHERE s.league = %s ORDER BY s.season, s.rank""", (league,)
    ).fetchall()


def player_rows(conn: psycopg.Connection, league: str, season: str | None = None) -> list[dict]:
    """Skater stats of one league; all seasons, or only one season when `season` is given."""
    if season:
        return conn.execute("SELECT * FROM player_stat WHERE league = %s AND season = %s", (league, season)).fetchall()
    return conn.execute("SELECT * FROM player_stat WHERE league = %s", (league,)).fetchall()


def goalie_rows(conn: psycopg.Connection, league: str, season: str | None = None) -> list[dict]:
    if season:
        return conn.execute("SELECT * FROM goalie_stat WHERE league = %s AND season = %s", (league, season)).fetchall()
    return conn.execute("SELECT * FROM goalie_stat WHERE league = %s", (league,)).fetchall()


def active_season(conn: psycopg.Connection, league: str) -> str | None:
    row = conn.execute("SELECT name FROM season WHERE league = %s AND state = 'active'", (league,)).fetchone()
    return row["name"] if row else None
