"""MS-051's input from the exchange archive (ADR-106)."""

import pandas as pd

from marketscope_research import provenance
from marketscope_research import run_exchanges as rx

COLS = ["event_id", "bookmaker_key", "market_type", "changed_at", "point", "price1", "price2", "limit1", "limit2"]


def moves(*rows):
    df = pd.DataFrame([(*r, -3.0, -110, -110, 500.0, 500.0) for r in rows], columns=COLS)
    return df.assign(changed_at=pd.to_datetime(df["changed_at"], utc=True))


def test_archive_and_table_give_the_same_input(tmp_path, monkeypatch):
    full = moves(("g", "pinnacle", "spreads", "2026-10-11T10:00:00Z"), ("g", "novig", "spreads", "2026-10-11T10:01:00Z"),
                 ("g", "kalshi", "totals", "2026-10-11T10:02:00Z"))
    other = moves(("other", "novig", "spreads", "2026-10-11T10:01:00Z"), ("g", "novig", "h2h", "2026-10-11T10:01:00Z"))
    archive = tmp_path / "a.parquet"
    pd.concat([full[full["bookmaker_key"] != "pinnacle"], other]).assign(source="oddspapi").to_parquet(archive)

    def frame(conn, query, params=()):
        if "FROM line_moves" in query:
            return full[full["bookmaker_key"].isin(params[1])].copy()
        return pd.DataFrame({"event_id": ["g"], "kickoff": ["2026-10-11T17:00:00Z"], "week": [5]})

    monkeypatch.setattr(rx, "_frame", frame)
    _, table, _ = rx.load(None, None, None)
    _, archived, _ = rx.load(None, None, None, archive)
    assert len(table) == 3
    assert provenance.frame_sha256(archived) == provenance.frame_sha256(table)
