import os
import pathlib

from dataclasses import asdict

import psycopg
from psycopg.rows import dict_row

from counts import TeamAsset
from models import Goalie, SeasonIds, Skater, Standing


def connect() -> psycopg.Connection:
    """DATABASE_URL, e.g. postgresql://user:pass@<dokploy-internal-host>:5432/hockey"""
    return psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row, autocommit=True)


def init(conn: psycopg.Connection) -> None:
    conn.execute((pathlib.Path(__file__).parent / "schema.sql").read_text())


class Store:
    """Every SQL statement of the app. The web pages only read; the importer also writes."""

    def __init__(self, conn: psycopg.Connection) -> None:
        self.conn = conn

    def _q(self, sql: str, params=None) -> list[dict]:
        return self.conn.execute(sql, params).fetchall()

    def _one(self, sql: str, params=None) -> dict | None:
        return self.conn.execute(sql, params).fetchone()

    def transaction(self):
        return self.conn.transaction()

    # ---- reads for the pages
    def ready(self, league: str) -> bool:
        """True once the importer has stored at least one standing for this league."""
        try:
            return bool(self._one("SELECT EXISTS (SELECT 1 FROM standing WHERE league = %s) AS e", (league,))["e"])
        except psycopg.errors.UndefinedTable:
            return False

    def season_rows(self, league: str) -> list[dict]:
        """One row per team per season of one league, oldest first: season, team_id, team_name, rank, state."""
        return self._q("""SELECT s.season, s.team_id, s.team_name, s.rank, se.state FROM standing s
                          JOIN season se ON se.league = s.league AND se.name = s.season
                          WHERE s.league = %s ORDER BY s.season, s.rank""", (league,))

    def champion_rows(self, league: str) -> list[dict]:
        """SM champions shaped like season_rows (rank 1, closed), so counts.Title counts them as it counts table winners."""
        return self._q("""SELECT name AS season, champion_id AS team_id, champion_name AS team_name, 1 AS rank, 'closed' AS state
                          FROM season WHERE league = %s AND champion_id IS NOT NULL ORDER BY name""", (league,))

    def _stats(self, table: str, league: str, season: str | None, stage: str) -> list[dict]:
        return self._q(f"SELECT * FROM {table} WHERE league = %s AND stage = %s AND (%s::text IS NULL OR season = %s)", (league, stage, season, season))

    def player_rows(self, league: str, season: str | None = None, stage: str = "regular") -> list[dict]:
        """Skater stats of one league and stage ('regular' or 'playoffs'); all seasons, or only one season when `season` is given."""
        return self._stats(Skater.TABLE, league, season, stage)

    def goalie_rows(self, league: str, season: str | None = None, stage: str = "regular") -> list[dict]:
        return self._stats(Goalie.TABLE, league, season, stage)

    def active_season(self, league: str) -> str | None:
        row = self._one("SELECT name FROM season WHERE league = %s AND state = 'active'", (league,))
        return row["name"] if row else None

    def team_assets(self) -> dict[str, TeamAsset]:
        """{teamId: colour and logo}; shared by all pages."""
        return {r["team_id"]: TeamAsset.from_row(r) for r in self._q("SELECT team_id, colour, logo, logo_mime FROM team")}

    def league_teams(self, league: str, season: str | None = None) -> dict[str, str]:
        """{team_id: latest name} of a league's clubs (only those of one season if given), for matching other sources' names."""
        rows = self._q("""SELECT DISTINCT ON (team_id) team_id, team_name FROM standing WHERE league = %s AND (%s::text IS NULL OR season = %s)
                          ORDER BY team_id, season DESC""", (league, season, season))
        return {r["team_id"]: r["team_name"] for r in rows}

    # ---- stats (importer)
    def replace_stats(self, kind: type, league: str, season: str, stage: str, rows: list) -> None:
        """Replace one season's stats of one stage (kind = Skater or Goalie) with `rows`."""
        with self.conn.transaction():
            self.conn.execute(f"DELETE FROM {kind.TABLE} WHERE league = %s AND season = %s AND stage = %s", (league, season, stage))
            self._insert(league, season, stage, rows)

    def insert_stats(self, league: str, season: str, stage: str, rows: list[Skater] | list[Goalie]) -> None:
        """Add rows, keeping what is stored (a row already there is left alone)."""
        with self.conn.transaction():
            self._insert(league, season, stage, rows)

    def _insert(self, league: str, season: str, stage: str, rows) -> None:
        for r in rows:
            self.conn.execute(type(r).insert_sql(), (league, season, stage) + r.values())

    def stat_count(self, kind: type, league: str, season: str, stage: str, column: str = "*") -> int:
        return self._one(f"SELECT count({column}) AS n FROM {kind.TABLE} WHERE league = %s AND season = %s AND stage = %s", (league, season, stage))["n"]

    def goalie_ids(self, league: str, season: str, stage: str) -> list[dict]:
        return self._q("SELECT id, player_name, team_code, gpi FROM goalie_stat WHERE league = %s AND season = %s AND stage = %s", (league, season, stage))

    def site_names(self, league: str, season: str, stage: str) -> list[dict]:
        """(player_name, team_code) of every stored skater and goalie of a season, to learn Swehockey's team codes."""
        return self._q("SELECT player_name, team_code FROM player_stat WHERE league = %s AND season = %s AND stage = %s"
                       " UNION ALL SELECT player_name, team_code FROM goalie_stat WHERE league = %s AND season = %s AND stage = %s",
                       (league, season, stage) * 2)

    def set_minutes(self, goalie_id: int, mip_seconds: int | None, valid: bool) -> None:
        self.conn.execute("UPDATE goalie_stat SET mip_seconds = %s, valid_ranking = %s WHERE id = %s", (mip_seconds, valid, goalie_id))

    # ---- standings, logos
    def save_standings(self, league: str, season: str, rows: list[Standing]) -> None:
        with self.conn.transaction():
            for r in rows:
                self.conn.execute("INSERT INTO team (team_id, logo_url) VALUES (%s, %s) ON CONFLICT (team_id) DO UPDATE SET logo_url = COALESCE(EXCLUDED.logo_url, team.logo_url)",
                                  (r.team_id, r.logo))
                self.conn.execute(
                    """INSERT INTO standing (league, season, team_id, team_name, rank, gp, w, otw, l, otl, gf, ga, pts)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                       ON CONFLICT (league, season, team_id) DO UPDATE SET team_name=EXCLUDED.team_name, rank=EXCLUDED.rank, gp=EXCLUDED.gp,
                       w=EXCLUDED.w, otw=EXCLUDED.otw, l=EXCLUDED.l, otl=EXCLUDED.otl, gf=EXCLUDED.gf, ga=EXCLUDED.ga, pts=EXCLUDED.pts""",
                    (league, season, r.team_id, r.team, r.rank, r.gp, r.w, r.otw, r.l, r.otl, r.gf, r.ga, r.pts))

    def has_standings(self, league: str, season: str) -> bool:
        return bool(self._one("SELECT 1 FROM standing WHERE league = %s AND season = %s LIMIT 1", (league, season)))

    def logos_missing(self) -> list[dict]:
        return self._q("SELECT team_id, logo_url FROM team WHERE logo IS NULL AND logo_url IS NOT NULL")

    def save_logo(self, team_id: str, content: bytes, mime: str, colour: str) -> None:
        self.conn.execute("UPDATE team SET logo=%s, logo_mime=%s, colour=%s WHERE team_id=%s", (content, mime, colour, team_id))

    # ---- seasons
    def seasons(self, league: str | None = None) -> list[dict]:
        """Every season row, newest first within a league."""
        return self._q("SELECT * FROM season WHERE %s::text IS NULL OR league = %s ORDER BY league, name DESC", (league, league))

    def known_seasons(self, league: str) -> dict[str, dict]:
        return {x["name"]: x for x in self._q("SELECT name, ssgt, state FROM season WHERE league = %s", (league,))}

    def active_ssgt(self, league: str) -> str | None:
        row = self._one("SELECT ssgt FROM season WHERE league = %s AND state = 'active'", (league,))
        return row["ssgt"] if row else None

    def add_season(self, league: str, ids: SeasonIds) -> None:
        self.conn.execute("""INSERT INTO season (league, name, ssgt, state, playoff_ssgt, playoff_state)
                             VALUES (%(league)s, %(name)s, %(ssgt)s, %(state)s, %(playoff_ssgt)s, %(playoff_state)s)""", {"league": league} | asdict(ids))

    def update_season_ids(self, league: str, ids: SeasonIds) -> None:
        self.conn.execute("""UPDATE season SET ssgt = COALESCE(ssgt, %(ssgt)s), playoff_ssgt = COALESCE(%(playoff_ssgt)s, playoff_ssgt),
                             playoff_state = COALESCE(%(playoff_state)s, playoff_state) WHERE league = %(league)s AND name = %(name)s""", {"league": league} | asdict(ids))

    def close_season(self, league: str, name: str) -> None:
        self.conn.execute("UPDATE season SET state = 'closed' WHERE league = %s AND name = %s", (league, name))

    def swehockey_done(self, league: str) -> set[str]:
        """Seasons whose Swehockey ids are final: no need to fetch them again."""
        return {r["name"] for r in self._q("SELECT name FROM season WHERE league = %s AND swe_regular IS NOT NULL AND (swe_playoff IS NOT NULL OR state = 'closed')", (league,))}

    def newest_season(self, league: str) -> str | None:
        return self._one("SELECT max(name) AS m FROM season WHERE league = %s", (league,))["m"]

    def add_swehockey_season(self, league: str, name: str) -> None:
        """A closed season the league site never had."""
        self.conn.execute("INSERT INTO season (league, name, state) VALUES (%s, %s, 'closed') ON CONFLICT DO NOTHING", (league, name))

    def set_swehockey_ids(self, league: str, name: str, regular: int | None, playoff: int | None) -> None:
        self.conn.execute("UPDATE season SET swe_regular = %s, swe_playoff = %s WHERE league = %s AND name = %s", (regular, playoff, league, name))

    def seasons_without_champion(self) -> list[dict]:
        return self._q("""SELECT league, name, playoff_ssgt, swe_playoff FROM season WHERE champion_id IS NULL
                          AND COALESCE(playoff_state, state) = 'closed' AND (playoff_ssgt IS NOT NULL OR swe_playoff IS NOT NULL)
                          ORDER BY league, name""")

    def set_champion(self, league: str, name: str, team_id: str, team_name: str) -> None:
        self.conn.execute("UPDATE season SET champion_id = %s, champion_name = %s WHERE league = %s AND name = %s", (team_id, team_name, league, name))
