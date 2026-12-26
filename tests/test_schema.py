import pathlib
import re

ROOT = pathlib.Path(__file__).parent.parent


def test_every_whole_number_column_is_int8_not_int4_in_the_schema():
    sql = (ROOT / "schema.sql").read_text()
    assert re.findall(r"\bint\b", sql) == [], "use bigint (INT64) for counts, ranks and ids"


def test_a_migration_converts_the_existing_int_columns_to_bigint():
    migration = (ROOT / "migrations" / "0004_bigint_counts.sql").read_text()
    assert "TYPE bigint" in migration and "TYPE int" not in migration.replace("TYPE bigint", "")
    assert migration.count("ALTER TABLE") >= 15


def test_no_rate_or_float_column_in_the_schema():
    sql = (ROOT / "schema.sql").read_text()
    assert re.findall(r"\b(numeric|real|double|float)\b", sql, re.I) == [], "rates are whole hundredths (bigint), not numeric or float"


def test_a_league_is_not_limited_to_the_two_with_sites():
    # Swehockey-only leagues (models.SWE_LEAGUES) use the same tables, so no CHECK may list the league keys; migration 0006 drops it
    assert "league IN" not in (ROOT / "schema.sql").read_text()
    assert "DROP CONSTRAINT IF EXISTS season_league_check" in (ROOT / "migrations" / "0006_more_leagues.sql").read_text()


def test_the_stage_checks_list_exactly_the_stages_the_views_label():
    # A stage the database accepts must have a label, or a player page's season line would raise a KeyError
    from views import STAGE
    checks = re.findall(r"CHECK \(stage IN \(([^)]*)\)\)", (ROOT / "schema.sql").read_text())
    assert checks and all(set(re.findall(r"'(\w+)'", c)) == set(STAGE) for c in checks)


def test_a_stat_row_is_unique_per_athlete_not_only_per_name_and_club():
    """shl.se 1990/91 lists a forward and a goalie called Magnus Lindberg at SSK: two athletes, one name and club."""
    migration = (ROOT / "migrations" / "0012_athlete_id.sql").read_text()
    assert migration.count("UNIQUE NULLS NOT DISTINCT (league, season, stage, player_uuid, athlete_id, player_name, team_code)") == 2


def test_a_stat_row_is_also_unique_per_birthdate():
    migration = (ROOT / "migrations" / "0013_birthdate.sql").read_text()
    assert "ADD COLUMN IF NOT EXISTS born" in migration
    assert migration.count("UNIQUE NULLS NOT DISTINCT (league, season, stage, player_uuid, athlete_id, born, player_name, team_code)") == 2
