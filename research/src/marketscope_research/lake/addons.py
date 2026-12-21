"""Venue add-ons to the research lake (MS-075, ADR-102; book groups MS-091).

A venue that OddsPapi serves one outcome per call (Polymarket) is stored beside the core dataset, never
inside it: rewriting the core fixture files would change the dataset ID that every frozen study cites.

Layout (under the lake directory):
  addons/<venue>/fixture=<id>.parquet   the core entries schema, the venue's book only
  addons/<venue>/manifest.parquet       fixture_id, rows, outcomes_present, outcomes_missing, first_entry,
                                        last_entry, file_sha256, catalog_sha256, schema_version,
                                        transform_version, requests, built_at

The add-on covers the core manifest's fixtures (same kickoffs and teams), so nothing new is matched to
`events`. History calls are free; no billable request is made. Raw responses are deleted once parsed.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

from . import store
from .oddspapi import OddsPapiError
from .parse import stream_entries

# Moneyline only (market 141; outcome 141 is participant 1, the home team, 142 the away team). Spreads
# and totals need one call per handicap per side; a later addendum can add them at Pinnacle's main line.
VENUES: dict[str, dict] = {
    "polymarket": {"book": "polymarket", "requests": [(141, 141), (141, 142)]},
    # Sportsbooks an Arizona bettor may use that the core dataset lacks (MS-091): full ladders, every main
    # market, three books per call like the core. `outcomes_present`/`outcomes_missing` hold book names here.
    # BetRivers, Bally and Desert Diamond share one odds supplier, so they are not independent prices.
    "arizona": {"groups": [["bet365", "fanatics", "thescore"], ["betrivers", "ballybet", "betmgm"],
                           ["desertdiamond", "betfred"]]},
}

COLUMNS = ["fixture_id", "rows", "outcomes_present", "outcomes_missing", "first_entry", "last_entry",
           "file_sha256", "catalog_sha256", "schema_version", "transform_version", "requests", "built_at"]


def venue_dir(venue: str, root: Path | None = None) -> Path:
    return (root or store.lake_dir()) / "addons" / venue


def read_manifest(venue: str, root: Path | None = None) -> pd.DataFrame:
    path = venue_dir(venue, root) / "manifest.parquet"
    return pd.read_parquet(path) if path.exists() else pd.DataFrame(columns=COLUMNS)


def record(venue: str, row: dict, root: Path | None = None) -> None:
    m = read_manifest(venue, root)
    m = m[m["fixture_id"] != row["fixture_id"]]
    new = pd.DataFrame([{**row, "schema_version": store.SCHEMA_VERSION,
                         "transform_version": store.TRANSFORM_VERSION,
                         "built_at": datetime.now(timezone.utc).isoformat()}]).reindex(columns=COLUMNS)
    m = pd.concat([m, new], ignore_index=True) if len(m) else new
    store._atomic_parquet(m, venue_dir(venue, root) / "manifest.parquet")


def facts(venue: str, fixture_id: str, root: Path | None = None) -> dict:
    path = venue_dir(venue, root) / f"fixture={fixture_id}.parquet"
    part = "book" if "groups" in VENUES[venue] else "outcome_id"
    t = pq.read_table(path, columns=[part, "created_at"]).to_pandas()
    return {"rows": len(t), "outcomes_present": ",".join(str(o) for o in sorted(t[part].unique())),
            "first_entry": t["created_at"].min().isoformat() if len(t) else None,
            "last_entry": t["created_at"].max().isoformat() if len(t) else None,
            "file_sha256": store.sha256_file(path)}


def dataset_id(venue: str, root: Path | None = None) -> str:
    """Identity of a venue add-on, as store.dataset_id is of the core: content, not build time."""
    m = read_manifest(venue, root)
    lines = sorted(f"{r.fixture_id}|{r.file_sha256}|{r.schema_version}|{r.transform_version}|{r.catalog_sha256}"
                   for r in m.itertuples())
    return f"{venue}-" + hashlib.sha256("\n".join(lines).encode()).hexdigest()[:16]


def verify(venue: str, root: Path | None = None) -> list[str]:
    """Recorded files missing or changed, and files not in the add-on manifest."""
    d = venue_dir(venue, root)
    m = read_manifest(venue, root)
    problems = []
    for r in m.itertuples():
        path = d / f"fixture={r.fixture_id}.parquet"
        if not path.exists():
            problems.append(f"{venue}: missing file for {r.fixture_id}")
        elif store.sha256_file(path) != r.file_sha256:
            problems.append(f"{venue}: file changed for {r.fixture_id}")
    recorded = set(m["fixture_id"])
    for p in d.glob("fixture=*.parquet") if d.exists() else []:
        if p.stem.removeprefix("fixture=") not in recorded:
            problems.append(f"{venue}: unrecorded file {p.name}")
    return problems


def no_history(err: OddsPapiError) -> bool:
    """OddsPapi's answer when a venue never listed an outcome, as opposed to a failed call."""
    text = str(err)
    return "HTTP 404" in text or "NOT_FOUND" in text or "No odds" in text or "no data" in text.lower()


def fetch_groups(client, fixture_id: str, groups: list[list[str]], raw: Path) -> tuple[list[Path], list[str]]:
    """Histories for each group of books. If a group has no history (one unlisted book can fail the whole
    call), its books are asked for one at a time, and those without any are returned as missing."""
    paths, missing = [], []
    for i, group in enumerate(groups):
        try:
            paths.append(client.historical_to_file(fixture_id, group, raw / f"{fixture_id}-g{i}.json"))
        except OddsPapiError as err:
            if not no_history(err):
                raise
            for book in group:
                try:
                    paths.append(client.historical_to_file(fixture_id, [book], raw / f"{fixture_id}-{book}.json"))
                except OddsPapiError as one:
                    if not no_history(one):
                        raise
                    missing.append(book)
    return paths, missing


def build(venue: str, client, log: Callable[..., None], limit: int | None = None,
          root: Path | None = None, now: pd.Timestamp | None = None) -> int:
    """Fetch the venue's history for every core fixture that has kicked off and is not yet recorded.
    Returns the number of fixtures that failed (recorded fixtures are skipped, so a rerun resumes)."""
    root = root or store.lake_dir()
    spec = VENUES[venue]
    core = store.read_manifest(root)
    catalog_sha = store.catalog_sha256(pd.read_parquet(root / "markets.parquet"))
    groups = spec.get("groups")
    requests = spec.get("requests", [])
    books = {b for g in groups for b in g} if groups else {spec["book"]}
    main_ids = (set(pd.read_parquet(root / "markets.parquet")["market_id"]) if groups
                else {m for m, _ in requests})
    now = now or pd.Timestamp.now(tz="UTC")
    done = set(read_manifest(venue, root)["fixture_id"])
    todo = core[(pd.to_datetime(core["kickoff"], utc=True) < now) & ~core["fixture_id"].isin(done)]
    todo = todo.sort_values("kickoff").head(limit) if limit else todo.sort_values("kickoff")
    raw = venue_dir(venue, root) / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    failed = 0
    log("addon.fixtures", venue=venue, count=len(todo), already=len(done))
    for f in todo.itertuples():
        try:
            paths, missing = [], []
            if groups:
                paths, missing = fetch_groups(client, f.fixture_id, groups, raw)
            for market, outcome in requests:
                dest = raw / f"{f.fixture_id}-{market}-{outcome}.json"
                try:
                    paths.append(client.historical_to_file(f.fixture_id, [spec["book"]], dest, outcome_id=outcome))
                except OddsPapiError as err:
                    if not no_history(err):
                        raise
                    missing.append(f"{market}:{outcome}")

            def stream():
                for path in paths:
                    with open(path, "rb") as fh:
                        yield from (e for e in stream_entries(fh, main_ids, f.kickoff) if e.book in books)

            rows = store.write_fixture(f.fixture_id, stream(), root, subdir=f"addons/{venue}")
            for path in paths:
                path.unlink()
            info = facts(venue, f.fixture_id, root)
            present = set(info["outcomes_present"].split(",")) if info["outcomes_present"] else set()
            missing = (sorted(books - present) if groups else
                       missing + [f"{m}:{o}" for m, o in requests
                                  if str(o) not in present and f"{m}:{o}" not in missing])
            record(venue, {"fixture_id": f.fixture_id, **info, "outcomes_missing": ",".join(missing),
                           "catalog_sha256": catalog_sha, "requests": json.dumps(groups or requests)}, root)
            log("addon.fixture", venue=venue, fixture=f.fixture_id, rows=rows, missing=",".join(missing))
        except (OddsPapiError, ValueError) as err:
            failed += 1
            log("addon.failed", venue=venue, fixture=f.fixture_id, error=str(err)[:300])
    log("addon.summary", venue=venue, fixtures=len(todo), failed=failed)
    return failed
