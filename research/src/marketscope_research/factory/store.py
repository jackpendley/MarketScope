"""Write a factory run and its best systems to the database (Addendum AJ). The only tables written are factory_runs and
factory_systems; each run replaces its slate's systems in one transaction."""

from __future__ import annotations

import json
from datetime import datetime

import pandas as pd
import psycopg

MOST = 1000
COLUMNS = ("id", "run_id", "family", "market", "source", "hours", "conditions", "games_early", "early", "games_later", "later",
           "bets", "mean", "se", "estimate", "stage")


def best(systems: pd.DataFrame, most: int = MOST) -> pd.DataFrame:
    """The highest shrunk estimates, plus every system that passed the early period and survived merging."""
    top = systems.nlargest(most, "estimate")
    return pd.concat([top, systems[systems["kept"] & ~systems["id"].isin(top["id"])]])


def rows(systems: pd.DataFrame, run_id: int) -> list[tuple]:
    out = []
    for r in systems.itertuples():
        stage = "validated" if r.validated else "passed" if r.passed else "scored"
        out.append((r.id, run_id, r.family, r.market, r.source, None if pd.isna(r.hours) else int(r.hours), list(r.conditions),
                    int(r.games_early), float(r.early), int(r.games_later), float(r.later), int(r.bets), float(r.mean),
                    float(r.se), float(r.estimate), stage))
    return out


def write(dsn: str, slate: str, systems: pd.DataFrame, info: dict, commit: str, through: datetime) -> int:
    with psycopg.connect(dsn, connect_timeout=15, prepare_threshold=None) as conn, conn.cursor() as cur:
        cur.execute("INSERT INTO factory_runs (slate, git_commit, through, info) VALUES (%s, %s, %s, %s) RETURNING id",
                    (slate, commit, through, json.dumps(info)))
        run_id = cur.fetchone()[0]
        cur.execute("DELETE FROM factory_systems WHERE run_id IN (SELECT id FROM factory_runs WHERE slate = %s)", (slate,))
        data = rows(best(systems), run_id)
        with cur.copy(f"COPY factory_systems ({', '.join(COLUMNS)}) FROM STDIN") as copy:
            for row in data:
                copy.write_row(row)
    return len(data)
