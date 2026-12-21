"""Player values for the site on synthetic rows: ranks within a position need enough plays."""

import pandas as pd

from marketscope_football.ratings import player_value_site as S


def test_ranks_are_within_season_and_group_among_players_with_enough_plays():
    df = pd.DataFrame({"season": [2025] * 4 + [2024], "group": ["QB", "QB", "QB", "WR", "QB"],
                       "plays": [900, 700, 50, 600, 800], "ppg": [1.0, 2.0, 9.0, 0.5, 3.0]})
    r = S._rank(df, ["season", "group"])
    # 2025 QBs rank by points per game; the 50-play QB is unranked; WR and the 2024 QB rank separately.
    assert r.iloc[0] == 2 and r.iloc[1] == 1 and pd.isna(r.iloc[2]) and r.iloc[3] == 1 and r.iloc[4] == 1


def test_the_committed_season_file_is_share_alike_and_covers_2016_to_2025():
    import json

    doc = json.loads(S.SEASON_FILE.read_text())
    assert doc["license"] == "CC-BY-SA-4.0" and "FTN Data via nflverse" in doc["notice"]
    seasons = {r["season"] for r in doc["rows"]}
    assert seasons == set(range(2016, 2026)) and all(r["plays"] >= S.MIN_FILE_PLAYS for r in doc["rows"])
