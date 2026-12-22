"""What F10 has learned (MS-103): the live model's standardized coefficients, for its description on /systems.

    STUDY_DATABASE_URL=... python -m marketscope_research.run_f10_model --out ../apps/web/lib/generated/f10-model.json

The same fit as the paper job (systems.f10_model on every finished season since 2016). Read-only and
descriptive: it tests nothing and changes nothing the system does.
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from . import systems as sy
from .data import connect
from .run_catalog import load_games

LABELS = {
    "home_line": "Home point spread", "total": "Point total", "division": "Division game",
    "neutral": "Neutral site", "home_rest": "Home days of rest", "away_rest": "Away days of rest",
    "home_bye": "Home team off a bye", "away_bye": "Away team off a bye", "home_short": "Home team on a short week",
    "away_short": "Away team on a short week", "away_travel_km": "Away team's travel distance",
    "away_tz_shift": "Away team's time-zone change", "away_body_clock": "Kickoff on the away team's body clock",
    "away_alt_change": "Away team's altitude change",
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", type=int, default=2026)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games = load_games(conn, (2016, args.season - 1))
    model = sy.f10_model(games)
    coef = model[-1].coef_[0]
    p = model.predict_proba(sy.f10_matrix(games))[:, 1]
    out = {
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "seasons": [2016, args.season - 1],
        "games": int(len(games)), "threshold": sy.F10_THRESHOLD,
        # How often it sees a side as at least 55%, on the games it was fitted to.
        "shareAboveThreshold": round(float(np.mean(np.maximum(p, 1 - p) >= sy.F10_THRESHOLD)), 3),
        # Change in the home team's chance of covering (points) for a one-standard-deviation increase, near 50%.
        "effects": [{"feature": f, "label": LABELS[f], "points": round(float(c) * 25, 2)}
                    for c, f in sorted(zip(coef, sy.F10_FEATURES), key=lambda x: -abs(x[0]))],
    }
    Path(args.out).write_text(json.dumps(out, indent=2) + "\n")


if __name__ == "__main__":
    main()
