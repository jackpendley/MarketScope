"""MS-174: a second, separate calculation of Addendum BM's bets on 2023-24, to catch mistakes in the first.

    python -m marketscope_research.check_crossed [--against]     # --against also compares it with crossed.py (needs STUDY_DATABASE_URL)

It shares no code with `crossed`, `small_markets` or the paid-history reader: DuckDB reads the raw answers as they were bought, the look comes from
the file name, times and teams from the answer itself, and results from the nflverse files. Only 2023 and 2024 can be read here: 2025 and 2026 are sealed.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import duckdb
import pandas as pd

REPO = Path(__file__).resolve().parents[3]
HISTORY = Path(os.environ.get("ODDS_HISTORY_DIR", REPO / "fixtures/the-odds-api/local/history"))
NFLVERSE = Path(os.environ["LAKE_DIR"]).parents[2] / "nflverse/local" if "LAKE_DIR" in os.environ else REPO / "fixtures/nflverse/local"
KEY = ["game", "market", "who", "first_side"]

ANSWER = """{timestamp: 'TIMESTAMP', data: 'STRUCT(commence_time TIMESTAMP, home_team VARCHAR, away_team VARCHAR, bookmakers STRUCT("key" VARCHAR,
    markets STRUCT("key" VARCHAR, last_update TIMESTAMP, outcomes STRUCT("name" VARCHAR, description VARCHAR, price DOUBLE, point DOUBLE)[])[])[])'}"""

# A name without its team tag, accents, punctuation and suffix, then the spelling nflverse uses.
MACROS = r"""
CREATE MACRO plain(n) AS trim(regexp_replace(regexp_replace(regexp_replace(lower(strip_accents(regexp_replace(n, '\s*\([^)]*\)\s*', ' ', 'g'))), '-', ' ', 'g'), '[^a-z ]', '', 'g'), '\s+', ' ', 'g'));
CREATE MACRO bare(n) AS regexp_replace(plain(n), ' (jr|sr|ii|iii|iv|v)$', '');
CREATE TABLE other(a VARCHAR, b VARCHAR);
INSERT INTO other VALUES ('kenneth gainwell','kenny gainwell'), ('chigoziem okonkwo','chig okonkwo'), ('joshua palmer','josh palmer'), ('gabriel davis','gabe davis'),
  ('josh dobbs','joshua dobbs'), ('michael woods','mike woods'), ('drew ogletree','andrew ogletree'), ('mitch trubisky','mitchell trubisky');
"""

PRICES = """
CREATE TABLE raw AS
SELECT regexp_extract(filename, '([^/]+)_([0-9.]+)h\\.json\\.gz$', 1) AS game, regexp_extract(filename, '_([0-9.]+)h\\.json\\.gz$', 1)::DOUBLE AS h,
       "timestamp" AS taken, data.commence_time AS starts, data.home_team AS home, data.away_team AS away, unnest(data.bookmakers) AS b
FROM read_json({files}, format='auto', compression='gzip', filename=true, columns={answer}, maximum_object_size=200000000) WHERE data.commence_time > "timestamp";
CREATE TABLE deep AS SELECT * EXCLUDE (b), b."key" AS book, unnest(b.markets) AS m FROM raw;
CREATE TABLE price AS
SELECT game, h, home, away, book, m."key" AS market, m.last_update AS polled, taken, unnest(m.outcomes) AS o, generate_subscripts(m.outcomes, 1) AS i FROM deep
WHERE taken - m.last_update <= INTERVAL 20 MINUTE;
CREATE TABLE quote AS
SELECT game, h, book, market, polled, taken,
       CASE WHEN market LIKE 'player_%' THEN coalesce(other.b, bare(o.description)) WHEN market = 'team_totals' THEN o.description ELSE '' END AS who,
       CASE WHEN o."name" IN ('Over', 'Yes', home) THEN TRUE WHEN o."name" IN ('Under', 'No', away) THEN FALSE END AS first_side,
       round(CASE WHEN market IN ('alternate_spreads', 'spreads_h1') AND o."name" = away THEN -o.point ELSE coalesce(o.point, 0) END + 0.0, 1) AS line,
       round(o.price, 3) AS price
FROM price LEFT JOIN other ON other.a = bare(o.description)
-- A feed now and then posts one line twice at two prices. The first one listed counts, as in the paid-history reader.
QUALIFY row_number() OVER (PARTITION BY game, h, book, market, o."name", o.description, o.point ORDER BY i) = 1;
"""

CROSS = """
CREATE TABLE bet AS
WITH pairs AS (
  SELECT j.game, j.h, j.market, j.who, j.first_side, j.line, j.book, j.price, p.price AS opposite, 1 / (1 / j.price + 1 / p.price) - 1 AS locked, abs(epoch(j.polled) - epoch(p.polled)) / 60 AS apart
  FROM quote j JOIN quote p ON p.book = 'pinnacle' AND p.game = j.game AND p.h = j.h AND p.market = j.market AND p.who = j.who AND p.line = j.line AND p.first_side <> j.first_side
  WHERE j.book IN ('draftkings', 'fanduel', 'betmgm', 'williamhill_us', 'hardrockbet') AND j.price BETWEEN 1.4999 AND 5.0001)
SELECT * FROM pairs WHERE locked > 0.000001 AND locked <= 0.06
QUALIFY row_number() OVER (PARTITION BY game, market, who, first_side ORDER BY h DESC, round(locked, 9) DESC, book, line) = 1;
CREATE TABLE sharp AS
SELECT DISTINCT a.game, a.market, a.who, a.line, 0.5 + (1 / a.price - 1 / b.price) / 2 AS p
FROM quote a JOIN quote b ON b.book = 'pinnacle' AND a.game = b.game AND a.h = b.h AND a.market = b.market AND a.who = b.who AND a.line = b.line AND a.first_side AND NOT b.first_side
WHERE a.book = 'pinnacle' AND a.h = 0.25 AND 1 / a.price + 1 / b.price BETWEEN 1.0000001 AND 1.15;
"""

RESULTS = """
CREATE TABLE stat AS SELECT game_id AS game, player_id AS id, bare(player_display_name) AS who, position, receptions, receiving_yards, rushing_yards, passing_yards, carries, attempts, completions, passing_tds
  FROM read_parquet({stats}) WHERE position IN ('QB', 'RB', 'WR', 'TE', 'FB');
CREATE TABLE snap AS SELECT DISTINCT game_id AS game, coalesce(other.b, bare(player)) AS who FROM read_parquet({snaps}) LEFT JOIN other ON other.a = bare(player) WHERE offense_snaps > 0;
CREATE TABLE play AS SELECT * FROM read_parquet({plays}, union_by_name=true);
CREATE TABLE longest AS SELECT game_id AS game, receiver_player_id AS id, max(receiving_yards) AS n FROM play WHERE complete_pass = 1 GROUP BY 1, 2;
CREATE TABLE scored AS SELECT game_id AS game, td_player_id AS id, count(*) AS n FROM play WHERE touchdown = 1 AND td_player_id IS NOT NULL GROUP BY 1, 2;
CREATE TABLE score AS SELECT game_id AS game, max(home_score) AS home, max(away_score) AS away, max(CASE WHEN qtr <= 2 THEN total_home_score END) AS home1, max(CASE WHEN qtr <= 2 THEN total_away_score END) AS away1 FROM play GROUP BY 1;
CREATE TABLE side AS SELECT DISTINCT game, home, away FROM raw;
CREATE TABLE graded AS
SELECT bet.*, CASE bet.market
    WHEN 'player_receptions' THEN coalesce(s.receptions, 0) WHEN 'player_reception_yds' THEN coalesce(s.receiving_yards, 0) WHEN 'player_rush_yds' THEN coalesce(s.rushing_yards, 0)
    WHEN 'player_rush_attempts' THEN coalesce(s.carries, 0) WHEN 'player_pass_yds' THEN coalesce(s.passing_yards, 0) WHEN 'player_pass_attempts' THEN coalesce(s.attempts, 0)
    WHEN 'player_pass_completions' THEN coalesce(s.completions, 0) WHEN 'player_pass_tds' THEN coalesce(s.passing_tds, 0)
    WHEN 'player_reception_longest' THEN coalesce(l.n, 0) WHEN 'player_anytime_td' THEN coalesce(t.n, 0) - 0.5
    WHEN 'team_totals' THEN CASE WHEN bet.who = side.home THEN score.home WHEN bet.who = side.away THEN score.away END
    WHEN 'alternate_totals' THEN score.home + score.away WHEN 'totals_h1' THEN score.home1 + score.away1
    WHEN 'alternate_spreads' THEN score.home - score.away WHEN 'spreads_h1' THEN score.home1 - score.away1 WHEN 'h2h_h1' THEN score.home1 - score.away1 END
    + CASE WHEN bet.market IN ('alternate_spreads', 'spreads_h1') THEN bet.line WHEN bet.market IN ('h2h_h1', 'player_anytime_td') THEN 0 ELSE -bet.line END AS beat,
  bet.market NOT LIKE 'player_%' OR s.id IS NOT NULL OR snap.who IS NOT NULL AS took_part,
  sharp.p
FROM bet LEFT JOIN stat s ON s.game = bet.game AND s.who = bet.who LEFT JOIN snap ON snap.game = bet.game AND snap.who = bet.who
  LEFT JOIN longest l ON l.game = bet.game AND l.id = s.id LEFT JOIN scored t ON t.game = bet.game AND t.id = s.id
  LEFT JOIN score ON score.game = bet.game LEFT JOIN side ON side.game = bet.game
  LEFT JOIN sharp ON sharp.game = bet.game AND sharp.market = bet.market AND sharp.who = bet.who AND sharp.line = bet.line AND bet.h > 0.25;
"""

FINAL = """
SELECT game, h, market, who, first_side, line, book, price, opposite, locked, apart,
  CASE WHEN NOT took_part THEN NULL WHEN beat = 0 THEN 0.0 WHEN (beat > 0) = first_side THEN price - 1 ELSE -1.0 END AS real,
  (CASE WHEN first_side THEN p ELSE 1 - p END) * price - 1 AS exact
FROM graded ORDER BY game, market, who, first_side
"""


def files(paths: list[Path]) -> str:
    return "[" + ", ".join(f"'{p}'" for p in paths) + "]"


def run(history: Path = HISTORY, nflverse: Path = NFLVERSE, seasons: tuple[int, ...] = (2023, 2024)) -> pd.DataFrame:
    if any(s not in (2023, 2024) for s in seasons):
        raise ValueError("2025 and 2026 are sealed")
    db = duckdb.connect()
    db.execute(MACROS)
    answers = [p for pull in ("props", "extra") for s in seasons for p in sorted((history / "raw" / pull / str(s)).glob("*.json.gz"))]
    db.execute(PRICES.format(files=files(answers), answer=ANSWER))
    db.execute(CROSS)
    local = lambda name: files([nflverse / f"{name}_{s}.parquet" for s in seasons])  # noqa: E731
    db.execute(RESULTS.format(stats=local("stats_player_week"), snaps=local("snap_counts"), plays=local("play_by_play")))
    return db.execute(FINAL).df()


def compare(mine: pd.DataFrame, theirs: pd.DataFrame) -> tuple[dict, pd.DataFrame]:
    """theirs: crossed.settle's rows. How many bets are in both, and in how many the look, book, line, price, profit or value differs."""
    t = theirs.rename(columns={"game_id": "game", "side1": "first_side"})
    m = mine.merge(t, on=KEY, how="outer", suffixes=("", "_t"), indicator=True)
    b = m[m["_merge"] == "both"]
    near = lambda c: ((b[c].astype(float) - b[f"{c}_t"].astype(float)).abs() < 1e-6) | (b[c].isna() & b[f"{c}_t"].isna())  # noqa: E731
    return {"both": len(b), "only here": int((m["_merge"] == "left_only").sum()), "only in crossed.py": int((m["_merge"] == "right_only").sum()),
            **{f"{c} differs": int((~near(c)).sum()) for c in ("h", "line", "price", "opposite", "real", "exact")}, "book differs": int((b["book"] != b["book_t"]).sum())}, m


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--against", action="store_true")
    ap.add_argument("--save", type=Path)
    args = ap.parse_args()
    b = run()
    print(f"{len(b)} bets, {b['real'].notna().sum()} settled: profit {100 * b['real'].mean():+.2f}%; value on the exact line {100 * b.dropna(subset=['real'])['exact'].mean():+.2f}% on {b.dropna(subset=['real'])['exact'].notna().sum()}")
    if args.save:
        b.to_parquet(args.save)
    if args.against:
        from . import crossed as cr
        from . import run_crossed as rc
        from .data import connect

        with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
            f, actual = rc.results(conn, rc.ft.OPENED)
        q = rc.load(rc.ft.OPENED, f.games, False)
        counts, m = compare(b, cr.settle(cr.bets(q), q, actual, cr.spread_out(q, actual)))
        print(counts)
        off = m[m["_merge"] != "both"]
        if len(off):
            print(off[[*KEY, "h", "h_t", "_merge"]].to_string())


if __name__ == "__main__":
    main()
