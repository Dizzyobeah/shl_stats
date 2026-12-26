import os
import pathlib

from dataclasses import asdict, fields

import psycopg
from psycopg.rows import dict_row

from counts import TeamAsset
from models import ClubInfo, CupTie, Fixture, GameRecord, Goalie, GoalieGame, PlayerProfile, SeasonIds, Skater, SkaterGame, Standing, TeamSeason


def connect() -> psycopg.Connection:
    """DATABASE_URL, e.g. postgresql://user:pass@<dokploy-internal-host>:5432/hockey"""
    return psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row, autocommit=True)


MIGRATIONS = pathlib.Path(__file__).parent / "migrations"


LOCK_KEY = 0x686F636B  # a session advisory lock: one instance at a time creates the schema and applies migrations


def init(conn: psycopg.Connection) -> list[str]:
    """Apply schema.sql (idempotent: the tables as they are now) and then every migration not yet applied. Returns the new ones.
    Runs under an advisory lock, so importer instances that start together do not apply a migration twice."""
    conn.execute("SELECT pg_advisory_lock(%s)", (LOCK_KEY,))
    try:
        conn.execute((pathlib.Path(__file__).parent / "schema.sql").read_text())
        return migrate(conn, MIGRATIONS)
    finally:
        conn.execute("SELECT pg_advisory_unlock(%s)", (LOCK_KEY,))


def migrate(conn: psycopg.Connection, folder: pathlib.Path) -> list[str]:
    """Run each migrations/NNNN_name.sql once, in name order, each in a transaction with its record in schema_migration.
    A migration that changes what stored data must hold also asks for the reload: it deletes the `loaded` markers of the stages
    to fetch again and the `refresh:<league>` states, so the queue refreshes those leagues right after start. Otherwise stored data is kept.
    Called from db.init under its lock."""
    done = {r["name"] for r in conn.execute("SELECT name FROM schema_migration").fetchall()}
    applied = []
    for path in sorted(folder.glob("*.sql")):
        if path.name in done:
            continue
        with conn.transaction():
            conn.execute(path.read_text())
            conn.execute("INSERT INTO schema_migration (name) VALUES (%s)", (path.name,))
        print("migration applied:", path.name, flush=True)
        applied.append(path.name)
    return applied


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
        return {r["team_id"]: TeamAsset.from_row(r) for r in self._q("SELECT team_id, colour, logo IS NOT NULL AS has_logo FROM team")}

    def logo(self, team_id: str) -> tuple[bytes, str] | None:
        """A team's logo bytes and type (the frontend's /logo route), None if it has none."""
        row = self._one("SELECT logo, logo_mime FROM team WHERE team_id = %s AND logo IS NOT NULL", (team_id,))
        return (bytes(row["logo"]), row["logo_mime"]) if row else None

    def league_teams(self, league: str, season: str | None = None) -> dict[str, str]:
        """{team_id: latest name} of a league's clubs (only those of one season if given), for matching other sources' names."""
        rows = self._q("""SELECT DISTINCT ON (team_id) team_id, team_name FROM standing WHERE league = %s AND (%s::text IS NULL OR season = %s)
                          ORDER BY team_id, season DESC""", (league, season, season))
        return {r["team_id"]: r["team_name"] for r in rows}

    def club_ids(self, league: str) -> dict[str, str]:
        """{club key: team id} of a league's clubs; the key is what stat rows carry as team_uuid (a club without a site uuid uses its team id)."""
        rows = self._q("""SELECT team_id, COALESCE(team_uuid, team_id) AS club FROM team WHERE team_id IN (SELECT team_id FROM standing WHERE league = %s)""", (league,))
        return {r["club"]: r["team_id"] for r in rows}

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

    # ---- the import queue (importer.Worker)
    def enqueue(self, league: str) -> bool:
        """Queue a league's refresh unless one is already queued or running. True if this call queued it."""
        return self.conn.execute("""INSERT INTO import_job (league) VALUES (%s) ON CONFLICT (league) WHERE state IN ('queued', 'running')
                                    DO NOTHING RETURNING id""", (league,)).fetchone() is not None

    def claim_job(self, worker: str) -> dict | None:
        """Take the oldest queued job for this worker. Jobs another instance holds are skipped, not waited for; a job left running by a
        dead instance is taken again after a day. ponytail: a day is the wait, a heartbeat would make it minutes."""
        return self._one("""UPDATE import_job SET state = 'running', worker = %s, started_at = now(), finished_at = NULL, error = NULL
                            WHERE id = (SELECT id FROM import_job WHERE state = 'queued' OR (state = 'running' AND started_at < now() - interval '24 hours')
                                        ORDER BY queued_at, id FOR UPDATE SKIP LOCKED LIMIT 1)
                            RETURNING id, league""", (worker,))

    def finish_job(self, job_id: int, error: str | None) -> None:
        self.conn.execute("""UPDATE import_job SET state = CASE WHEN %s::text IS NULL THEN 'done' ELSE 'failed' END, error = %s, finished_at = now()
                             WHERE id = %s""", (error, error, job_id))

    # ---- standings, logos
    def save_standings(self, league: str, season: str, rows: list[Standing]) -> None:
        with self.conn.transaction():
            for r in rows:
                self.conn.execute("""INSERT INTO team (team_id, logo_url, team_uuid) VALUES (%s, %s, %s) ON CONFLICT (team_id) DO UPDATE SET
                                     logo_url = COALESCE(EXCLUDED.logo_url, team.logo_url), team_uuid = COALESCE(EXCLUDED.team_uuid, team.team_uuid)""",
                                  (r.team_id, r.logo, r.team_uuid))
                self.conn.execute(
                    """INSERT INTO standing (league, season, team_id, team_name, rank, gp, w, otw, l, otl, gf, ga, pts, grp)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                       ON CONFLICT (league, season, team_id) DO UPDATE SET team_name=EXCLUDED.team_name, rank=EXCLUDED.rank, gp=EXCLUDED.gp,
                       w=EXCLUDED.w, otw=EXCLUDED.otw, l=EXCLUDED.l, otl=EXCLUDED.otl, gf=EXCLUDED.gf, ga=EXCLUDED.ga, pts=EXCLUDED.pts, grp=EXCLUDED.grp""",
                    (league, season, r.team_id, r.team, r.rank, r.gp, r.w, r.otw, r.l, r.otl, r.gf, r.ga, r.pts, r.group))

    def save_swe_table(self, league: str, season: str, series: int, rows: list[Standing]) -> None:
        """Replace one series' table (a Swehockey-only league's qualifier, see models.extra_series)."""
        with self.conn.transaction():
            self.conn.execute("DELETE FROM swe_table WHERE league = %s AND season = %s AND series_id = %s", (league, season, series))
            for r in rows:
                self.conn.execute("""INSERT INTO swe_table (league, season, series_id, rank, team, gp, w, otw, l, otl, gf, ga, pts)
                                      VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                                  (league, season, series, r.rank, r.team, r.gp, r.w, r.otw, r.l, r.otl, r.gf, r.ga, r.pts))

    def save_cup(self, league: str, season: str, series: int, ties: list[CupTie]) -> None:
        """Replace one series' playoff tree."""
        with self.conn.transaction():
            self.conn.execute("DELETE FROM swe_cup WHERE league = %s AND season = %s AND series_id = %s", (league, season, series))
            for i, t in enumerate(ties):
                self.conn.execute("""INSERT INTO swe_cup (league, season, series_id, position, round, tie, home, away, score)
                                      VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""", (league, season, series, i, t.round, t.tie, t.home, t.away, t.score))

    def cup_rows(self, league: str, season: str) -> list[dict]:
        """A season's playoff trees, each tie with the name of its series, in page order."""
        return self._q("""SELECT c.series_id, s.name AS series, c.round, c.tie, c.home, c.away, c.score FROM swe_cup c
                          JOIN swe_series s USING (league, season, series_id) WHERE c.league = %s AND c.season = %s
                          ORDER BY s.position, c.position""", (league, season))

    def has_swe_table(self, league: str, season: str, series: int) -> bool:
        return bool(self._one("SELECT 1 FROM swe_table WHERE league = %s AND season = %s AND series_id = %s LIMIT 1", (league, season, series)))

    def has_standings(self, league: str, season: str) -> bool:
        return bool(self._one("SELECT 1 FROM standing WHERE league = %s AND season = %s LIMIT 1", (league, season)))

    def logos_missing(self, league: str) -> list[dict]:
        return self._q("""SELECT DISTINCT t.team_id, t.logo_url FROM team t JOIN standing s USING (team_id)
                          WHERE s.league = %s AND t.logo IS NULL AND t.logo_url IS NOT NULL""", (league,))

    def grey_colours(self, league: str) -> list[dict]:
        """The league's clubs still on the default grey, with their stored logo (if any)."""
        return self._q("""SELECT DISTINCT t.team_id, t.logo, t.logo_mime FROM team t JOIN standing s USING (team_id)
                          WHERE s.league = %s AND t.colour = '#7a869a'""", (league,))

    def save_colour(self, team_id: str, colour: str) -> None:
        self.conn.execute("UPDATE team SET colour=%s WHERE team_id=%s", (colour, team_id))

    def swe_teams_without_logo(self, league: str) -> dict[str, str]:
        """{team_id: latest name} of a league's clubs that have no logo url yet (the Swehockey-only leagues' clubs)."""
        rows = self._q("""SELECT DISTINCT ON (s.team_id) s.team_id, s.team_name FROM standing s JOIN team t USING (team_id)
                          WHERE s.league = %s AND t.logo_url IS NULL AND t.logo IS NULL ORDER BY s.team_id, s.season DESC""", (league,))
        return {r["team_id"]: r["team_name"] for r in rows}

    def save_logo_url(self, team_id: str, url: str) -> None:
        self.conn.execute("UPDATE team SET logo_url = %s WHERE team_id = %s AND logo_url IS NULL", (url, team_id))

    def save_logo(self, team_id: str, content: bytes, mime: str, colour: str) -> None:
        self.conn.execute("UPDATE team SET logo=%s, logo_mime=%s, colour=%s WHERE team_id=%s", (content, mime, colour, team_id))

    # ---- what the importer has loaded (so a restart does not fetch it again)
    def is_empty(self) -> bool:
        return bool(self._one("SELECT NOT EXISTS (SELECT 1 FROM standing) AS e")["e"])

    def is_loaded(self, league: str, season: str, stage: str, step: str) -> bool:
        """True once a closed season's stage has been fetched completely for one step ('stats', 'games' or 'champion')."""
        return self._one("SELECT 1 FROM loaded WHERE league = %s AND season = %s AND stage = %s AND step = %s",
                         (league, season, stage, step)) is not None

    def mark_loaded(self, league: str, season: str, stage: str, step: str) -> None:
        self.conn.execute("INSERT INTO loaded (league, season, stage, step) VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING",
                          (league, season, stage, step))

    def get_state(self, key: str):
        row = self._one("SELECT at FROM import_state WHERE key = %s", (key,))
        return row["at"] if row else None

    def set_state(self, key: str) -> None:
        self.conn.execute("INSERT INTO import_state (key, at) VALUES (%s, now()) ON CONFLICT (key) DO UPDATE SET at = now()", (key,))

    # ---- player pages and team games (web)
    def player(self, league: str, uuid: str) -> dict | None:
        return self._one("SELECT * FROM player WHERE league = %s AND player_uuid = %s", (league, uuid))

    def photos(self, league: str) -> dict[str, str]:
        return {r["player_uuid"]: r["photo_url"] for r in self._q("SELECT player_uuid, photo_url FROM player WHERE league = %s AND photo_url IS NOT NULL", (league,))}

    def season_lines(self, kind: type, league: str, uuid: str) -> list[dict]:
        """A player's stat rows (kind = Skater or Goalie), newest season first: the rows with the uuid, the rows of the same athlete id,
        rows with no id of the same name and birthdate, and (no id, no birthdate) rows of the same name."""
        t = kind.TABLE
        return self._q(f"""SELECT * FROM {t} WHERE league = %s AND (player_uuid = %s
                           OR athlete_id IN (SELECT athlete_id FROM {t} WHERE league = %s AND player_uuid = %s AND athlete_id IS NOT NULL)
                           OR (player_uuid IS NULL AND athlete_id IS NULL AND born IS NOT NULL AND (player_name, born) IN
                               (SELECT player_name, born FROM {t} WHERE league = %s AND (player_uuid = %s OR athlete_id IN
                                (SELECT athlete_id FROM {t} WHERE league = %s AND player_uuid = %s AND athlete_id IS NOT NULL)) AND born IS NOT NULL))
                           OR (player_uuid IS NULL AND athlete_id IS NULL AND born IS NULL AND
                               player_name IN (SELECT player_name FROM {t} WHERE league = %s AND player_uuid = %s))) ORDER BY season DESC, stage, team_code""",
                       (league, uuid, league, uuid, league, uuid, league, uuid, league, uuid))

    def game_log_rows(self, kind: type, league: str, uuid: str) -> list[dict]:
        """A player's stored game log (kind = SkaterGame or GoalieGame), newest game first."""
        return self._q(f"SELECT * FROM {kind.TABLE} WHERE league = %s AND player_uuid = %s ORDER BY played_on DESC", (league, uuid))

    def game_seasons(self, league: str) -> list[str]:
        return [r["season"] for r in self._q("SELECT DISTINCT season FROM game WHERE league = %s ORDER BY season DESC", (league,))]

    @staticmethod
    def _game_records(rows: list[dict]) -> list[GameRecord]:
        names = [f.name for f in fields(GameRecord) if not f.metadata.get("skip")]
        return [GameRecord(**{n: (str(r[n]) if n == "played_on" else r[n]) for n in names}) for r in rows]

    def team_games(self, league: str, season: str, team_id: str) -> list[GameRecord]:
        return self._game_records(self._q("SELECT * FROM game WHERE league = %s AND season = %s AND (home_id = %s OR away_id = %s) ORDER BY played_on, game_uuid",
                                          (league, season, team_id, team_id)))

    def latest_games(self, league: str) -> list[GameRecord]:
        """The games of the newest day with any played."""
        return self._game_records(self._q("SELECT * FROM game WHERE league = %s AND played_on = (SELECT max(played_on) FROM game WHERE league = %s) ORDER BY game_uuid",
                                          (league, league)))

    FIXTURE_COLUMNS = ("played_on", "starts", "home_name", "away_name", "venue", "home_goals", "away_goals", "state", "decided_in", "home_id", "away_id")

    def replace_fixtures(self, league: str, fixtures: list[Fixture], first: str, last: str | None = None) -> None:
        """Replace a league's fixtures dated first..last (no end: from `first` on) with `fixtures`."""
        cols = self.FIXTURE_COLUMNS
        with self.conn.transaction():
            self.conn.execute("DELETE FROM fixture WHERE league = %s AND played_on >= %s AND (%s::date IS NULL OR played_on <= %s)", (league, first, last, last))
            for f in fixtures:
                self.conn.execute(f"INSERT INTO fixture (league, {', '.join(cols)}) VALUES (%s{', %s' * len(cols)})", (league, *(getattr(f, c) for c in cols)))

    def fixtures_on(self, league: str, day: str) -> list[Fixture]:
        cols = self.FIXTURE_COLUMNS
        return [Fixture(**{c: (str(r[c]) if c == "played_on" else r[c]) for c in cols}) for r in
                self._q("SELECT * FROM fixture WHERE league = %s AND played_on = %s ORDER BY starts, home_name", (league, day))]

    def fixtures_from(self, league: str, day: str) -> list[Fixture]:
        """The games of the first day with any from `day` on (today's, else the next game day's); none once the season has no more."""
        cols = self.FIXTURE_COLUMNS
        return [Fixture(**{c: (str(r[c]) if c == "played_on" else r[c]) for c in cols}) for r in
                self._q("""SELECT * FROM fixture WHERE league = %s AND played_on = (SELECT min(played_on) FROM fixture WHERE league = %s AND played_on >= %s)
                           ORDER BY starts, home_name""", (league, league, day))]

    def try_lock(self, key: str) -> bool:
        """Take a session lock named `key` (held while this connection lives; asking again by the holder succeeds): one instance does a job."""
        return self._one("SELECT pg_try_advisory_lock(hashtext(%s)) AS ok", (key,))["ok"]

    # ---- search and the season and club pages (web)
    def season_standings(self, league: str, season: str) -> list[dict]:
        return self._q("SELECT * FROM standing WHERE league = %s AND season = %s ORDER BY grp, rank", (league, season))

    def season_champion(self, league: str, season: str) -> tuple[str, str] | None:
        row = self._one("SELECT champion_id, champion_name FROM season WHERE league = %s AND name = %s", (league, season))
        return (row["champion_id"], row["champion_name"]) if row and row["champion_id"] else None

    def search_players(self) -> list[tuple]:
        """(league, player uuid, name) of every player with a stored row (the players search finds)."""
        rows = self._q("""SELECT DISTINCT league, player_uuid, player_name FROM (SELECT league, player_uuid, player_name FROM player_stat
                          UNION SELECT league, player_uuid, player_name FROM goalie_stat) x WHERE player_uuid IS NOT NULL
                          ORDER BY league, player_name""")
        return [(r["league"], r["player_uuid"], r["player_name"]) for r in rows]

    def search_teams(self) -> list[tuple]:
        """(league, team id, latest name) of every club in a standings table."""
        rows = self._q("SELECT DISTINCT ON (league, team_id) league, team_id, team_name FROM standing ORDER BY league, team_id, season DESC")
        return [(r["league"], r["team_id"], r["team_name"]) for r in rows]

    def search_seasons(self) -> list[tuple]:
        return [(r["league"], r["name"]) for r in self._q("SELECT league, name FROM season ORDER BY league, name DESC")]

    def final_rows(self, league: str) -> list[dict]:
        """Every season of a league with its SM final (name, champion_id, finalist_id), newest first; counts.Honours reads them."""
        return self._q("SELECT name, champion_id, finalist_id FROM season WHERE league = %s AND champion_id IS NOT NULL ORDER BY name DESC", (league,))

    def team_uuid(self, team_id: str) -> str | None:
        """The club key its player rows carry: the site's uuid, or the team id of a club only Swehockey knows (see club_keys)."""
        row = self._one("SELECT COALESCE(team_uuid, team_id) AS club FROM team WHERE team_id = %s", (team_id,))
        return row["club"] if row else None

    # ---- club keys on rows the site did not give one (Swehockey rows: SDHL 2011/12-2015/16, SHL goalies 2000/01-2005/06)
    def rows_without_club(self, league: str) -> list[tuple[str, str]]:
        rows = self._q(f"""SELECT DISTINCT season, team_code FROM (SELECT league, season, team_code, team_uuid FROM {Skater.TABLE}
                           UNION SELECT league, season, team_code, team_uuid FROM {Goalie.TABLE}) x
                           WHERE league = %s AND team_uuid IS NULL ORDER BY season, team_code""", (league,))
        return [(r["season"], r["team_code"]) for r in rows]

    def code_clubs(self, league: str) -> dict[str, str]:
        """{team code: club uuid} as the site's rows give them, the newest season's pairing for a code."""
        rows = self._q(f"""SELECT DISTINCT ON (team_code) team_code, team_uuid FROM {Skater.TABLE}
                           WHERE league = %s AND team_uuid IS NOT NULL ORDER BY team_code, season DESC""", (league,))
        return {r["team_code"]: r["team_uuid"] for r in rows}

    def club_keys(self) -> dict[str, str]:
        # ponytail: a club without a site uuid is keyed by its team id (e.g. 'swe:Ormsta HC') in the team_uuid column
        return {r["team_id"]: r["club"] for r in self._q("SELECT team_id, COALESCE(team_uuid, team_id) AS club FROM team")}

    def set_row_club(self, league: str, season: str, team_code: str, key: str) -> None:
        for table in (Skater.TABLE, Goalie.TABLE):
            self.conn.execute(f"UPDATE {table} SET team_uuid = %s WHERE league = %s AND season = %s AND team_code = %s AND team_uuid IS NULL",
                              (key, league, season, team_code))

    # ---- team pages
    def club_uuids(self, league: str) -> list[str]:
        """The clubs of a league: those of its standings that have a site uuid."""
        return [r["team_uuid"] for r in self._q("""SELECT DISTINCT t.team_uuid FROM standing s JOIN team t ON t.team_id = s.team_id
                                                  WHERE s.league = %s AND t.team_uuid IS NOT NULL""", (league,))]

    def save_club(self, league: str, c: ClubInfo) -> None:
        cols = ClubInfo.columns()
        self.conn.execute(f"""INSERT INTO {ClubInfo.TABLE} (league, {', '.join(cols)}) VALUES (%s, {', '.join(['%s'] * len(cols))})
                              ON CONFLICT (league, team_uuid) DO UPDATE SET {', '.join(f'{c} = EXCLUDED.{c}' for c in cols if c != 'team_uuid')}""",
                          (league,) + c.values())

    def club_info(self, league: str, team_uuid: str) -> dict | None:
        return self._one(f"SELECT * FROM {ClubInfo.TABLE} WHERE league = %s AND team_uuid = %s", (league, team_uuid))

    def team_stats_loaded(self, league: str, season: str) -> bool:
        return self._one(f"SELECT 1 FROM {TeamSeason.TABLE} WHERE league = %s AND season = %s LIMIT 1", (league, season)) is not None

    def replace_team_seasons(self, league: str, season: str, rows: list[TeamSeason]) -> None:
        with self.conn.transaction():
            self.conn.execute(f"DELETE FROM {TeamSeason.TABLE} WHERE league = %s AND season = %s", (league, season))
            for ts in rows:
                self.conn.execute(TeamSeason.insert_sql(), (league,) + ts.values())

    def rosters(self, league: str, team_uuid: str) -> dict[str, tuple[list[dict], list[dict]]]:
        """A club's regular-season skaters and goalies of every season (by club key), newest season first, in two queries."""
        out: dict[str, tuple[list[dict], list[dict]]] = {}
        for side, t in enumerate((Skater.TABLE, Goalie.TABLE)):
            for r in self._q(f"""SELECT * FROM {t} WHERE league = %s AND team_uuid = %s AND stage = 'regular'
                                 ORDER BY season DESC, player_name""", (league, team_uuid)):
                out.setdefault(r["season"], ([], []))[side].append(r)
        return dict(sorted(out.items(), reverse=True))

    def team_seasons(self, league: str, team_uuid: str) -> list[dict]:
        return self._q(f"SELECT * FROM {TeamSeason.TABLE} WHERE league = %s AND team_uuid = %s ORDER BY season DESC", (league, team_uuid))

    def team_standings(self, league: str, team_id: str) -> list[dict]:
        return self._q("SELECT * FROM standing WHERE league = %s AND team_id = %s ORDER BY season DESC", (league, team_id))

    # ---- games, profiles and game logs (importer)
    def teams_missing_uuid(self, league: str) -> list[dict]:
        """A league's seasons (league, season, ssgt) whose standings have a club without a games-module uuid, newest first."""
        return self._q("""SELECT DISTINCT s.league, s.name AS season, s.ssgt FROM season s JOIN standing st ON st.league = s.league AND st.season = s.name
                          JOIN team t ON t.team_id = st.team_id WHERE s.league = %s AND t.team_uuid IS NULL AND s.ssgt IS NOT NULL ORDER BY s.name DESC""", (league,))

    def team_ids_by_uuid(self) -> dict[str, str]:
        return {r["team_uuid"]: r["team_id"] for r in self._q("SELECT team_uuid, team_id FROM team WHERE team_uuid IS NOT NULL")}

    def save_profile(self, league: str, p: PlayerProfile) -> None:
        cols = [f.name for f in fields(PlayerProfile)]
        sets = ", ".join(f"{c} = EXCLUDED.{c}" for c in cols[1:])
        self.conn.execute(f"INSERT INTO player (league, {', '.join(cols)}) VALUES ({', '.join(['%s'] * (len(cols) + 1))}) "
                          f"ON CONFLICT (league, player_uuid) DO UPDATE SET {sets}", (league,) + tuple(getattr(p, c) for c in cols))

    def missing_profile_ids(self, league: str) -> list[str]:
        rows = self._q("""SELECT DISTINCT player_uuid FROM (SELECT league, player_uuid FROM player_stat UNION SELECT league, player_uuid FROM goalie_stat) x
                          WHERE league = %s AND player_uuid IS NOT NULL AND player_uuid NOT IN (SELECT player_uuid FROM player WHERE league = %s)""",
                       (league, league))
        return [r["player_uuid"] for r in rows]

    def players_to_log(self, league: str, season: str, refetch: bool) -> list[str]:
        """Players with a uuid in a season's stats; unless `refetch`, only those whose game log is not stored yet."""
        done = "" if refetch else " AND player_uuid NOT IN (SELECT player_uuid FROM game_log_done WHERE league = %s AND season = %s)"
        rows = self._q(f"""SELECT player_uuid FROM player_stat WHERE league = %s AND season = %s AND player_uuid IS NOT NULL{done} UNION
                           SELECT player_uuid FROM goalie_stat WHERE league = %s AND season = %s AND player_uuid IS NOT NULL{done}""",
                       (league, season) + (() if refetch else (league, season)) + (league, season) + (() if refetch else (league, season)))
        return [r["player_uuid"] for r in rows]

    def replace_game_log(self, league: str, season: str, uuid: str, games: list) -> None:
        with self.conn.transaction():
            for table in (SkaterGame.TABLE, GoalieGame.TABLE):
                self.conn.execute(f"DELETE FROM {table} WHERE league = %s AND season = %s AND player_uuid = %s", (league, season, uuid))
            for g in games:
                self.conn.execute(type(g).insert_sql(), (league, season) + g.values())
            self.conn.execute("INSERT INTO game_log_done (league, season, player_uuid) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING", (league, season, uuid))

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

    def save_swe_season(self, league: str, name: str, state: str, regular: int, playoff: int | None, series: list[tuple[int, str]] = ()) -> None:
        """A season of a Swehockey-only league, with its menu of series. An existing season keeps its state (closing is close_season's job)."""
        self.conn.execute("""INSERT INTO season (league, name, state, swe_regular, swe_playoff) VALUES (%s, %s, %s, %s, %s)
                             ON CONFLICT (league, name) DO UPDATE SET swe_regular = EXCLUDED.swe_regular, swe_playoff = EXCLUDED.swe_playoff""",
                          (league, name, state, regular, playoff))
        if series:
            self.conn.execute("DELETE FROM swe_series WHERE league = %s AND season = %s", (league, name))
            for pos, (sid, sname) in enumerate(series):
                self.conn.execute("INSERT INTO swe_series (league, season, series_id, name, position) VALUES (%s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
                                  (league, name, sid, sname, pos))

    def swe_series(self, league: str, season: str | None = None) -> list[dict]:
        """The series of a league's seasons (one season if given), newest season first, each in menu order."""
        return self._q("""SELECT season, series_id, name FROM swe_series WHERE league = %s AND (%s::text IS NULL OR season = %s)
                          ORDER BY season DESC, position""", (league, season, season))

    def set_swehockey_ids(self, league: str, name: str, regular: int | None, playoff: int | None) -> None:
        self.conn.execute("UPDATE season SET swe_regular = %s, swe_playoff = %s WHERE league = %s AND name = %s", (regular, playoff, league, name))

    def seasons_without_champion(self, league: str) -> list[dict]:
        return self._q("""SELECT league, name, playoff_ssgt, swe_playoff FROM season WHERE league = %s AND (champion_id IS NULL OR finalist_id IS NULL)
                          AND COALESCE(playoff_state, state) = 'closed' AND (playoff_ssgt IS NOT NULL OR swe_playoff IS NOT NULL)
                          ORDER BY league, name""", (league,))

    def set_champion(self, league: str, name: str, team_id: str, team_name: str, finalist_id: str | None = None) -> None:
        self.conn.execute("UPDATE season SET champion_id = %s, champion_name = %s, finalist_id = %s WHERE league = %s AND name = %s",
                          (team_id, team_name, finalist_id, league, name))
