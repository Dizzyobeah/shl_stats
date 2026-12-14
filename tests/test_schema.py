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
