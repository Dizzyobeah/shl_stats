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


def _stats(conn: psycopg.Connection, table: str, league: str, season: str | None, stage: str) -> list[dict]:
    return conn.execute(f"SELECT * FROM {table} WHERE league = %s AND stage = %s AND (%s::text IS NULL OR season = %s)",
                        (league, stage, season, season)).fetchall()


def player_rows(conn: psycopg.Connection, league: str, season: str | None = None, stage: str = "regular") -> list[dict]:
    """Skater stats of one league and stage ('regular' or 'playoffs'); all seasons, or only one season when `season` is given."""
    return _stats(conn, "player_stat", league, season, stage)


def goalie_rows(conn: psycopg.Connection, league: str, season: str | None = None, stage: str = "regular") -> list[dict]:
    return _stats(conn, "goalie_stat", league, season, stage)


def champion_rows(conn: psycopg.Connection, league: str) -> list[dict]:
    """SM champions shaped like season_rows (rank 1, closed), so counts.titles counts them as it counts table winners."""
    return conn.execute(
        """SELECT name AS season, champion_id AS team_id, champion_name AS team_name, 1 AS rank, 'closed' AS state
           FROM season WHERE league = %s AND champion_id IS NOT NULL ORDER BY name""", (league,)).fetchall()


def active_season(conn: psycopg.Connection, league: str) -> str | None:
    row = conn.execute("SELECT name FROM season WHERE league = %s AND state = 'active'", (league,)).fetchone()
    return row["name"] if row else None
