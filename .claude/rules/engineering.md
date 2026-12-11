# Engineering rules for this project

These apply to every change, by hand or by an agent. They keep the code easy to test, change and reuse.

## Test first (TDD)
1. **Red:** write or change the test first (`tests/test_<module>.py`) and run it; see it fail for the right reason.
2. **Green:** write the least code that makes it pass.
3. **Refactor:** remove duplication with the tests green. Run the whole suite before you finish: `.venv/bin/python -m pytest tests -q`.
- A bug fix starts with a test that reproduces the bug.
- Tests need no database, network or Streamlit. Use the doubles in `tests/fakes.py` (`FakeHttp`/`Resp`, `FakeConn`) or a small fake class; add to `fakes.py` when a double is needed twice.
- Test behaviour through the public methods; assert on returned values and on the SQL/params a fake recorded.
- Don't call the real shl.se, sdhl.se or swehockey sites from a test.

## Classes and data classes
- Data that travels between layers is a `@dataclass` (`frozen=True` unless it is built up step by step): `models.py` for rows, ids and games; `counts.py` for career totals, races and titles. No bare dicts with agreed-upon keys, except database rows straight from `psycopg` (`dict_row`), which are turned into dataclasses at the boundary.
- Behaviour that belongs to one concept is a class with a small public surface: `LeagueSite` (one league's API), `Swehockey` (its pages), `Store` (every SQL statement), `Importer` (the import runs), `Playoff`/`Series`, `TeamMatcher`, `GoalieMatcher`, `TeamCodes`, `ChampionFinder`, `LeaderSpec`, `TitleChart`.
- A class gets what it depends on through its constructor (`http`, `conn`, `sites`, `pause`), never by reaching for a global, so a test can pass a fake. Pure logic goes in methods that take values and return values.
- Prefer a new subclass or an extra instance (a `League`, a `LeaderSpec`) over a new copy of a function. A second league, stage or page should be data, not code.
- Plain functions are fine for small pure helpers (`mmss_to_seconds`, `brand_colour`, the page parsers).

## DRY
- One place per fact: SQL only in `db.Store`, API shapes only in `league_site.py`/`models.py`, theme values only in `views.THEMES` (mirrored once in `.streamlit/config.toml`), display strings for a page only in `views.py`.
- When you copy a block a second time, stop and extract it: a method, a base class (`_Stat`, `CareerBook`, `CareerTable`) or a data table (`SkaterTable.COLUMNS`). Insert statements and column lists come from the dataclass fields.
- Don't add parameters, options or layers for a case that does not exist yet.

## Layers (imports go downward only)
`models.py` → `counts.py`, `playoff.py` (pure) → `league_site.py`, `swehockey.py` (I/O + parsing) → `db.py` (`Store`) → `importer.py`; `views.py` (pure, no Streamlit) → `ui.py`, `leaders.py`, pages (the only files that import Streamlit; pages stay a few lines long).

## Habits
- Keep behaviour the same when refactoring; compare real output before and after, not just green tests.
- Mark a deliberate shortcut with a `ponytail:` comment naming its limit.
- Update `CLAUDE.md` when the structure or a command changes.
