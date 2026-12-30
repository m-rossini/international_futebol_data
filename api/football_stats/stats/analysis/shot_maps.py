"""Shot Maps Open Data event loading.

Reads normalized event files from ``data/events/`` (one Parquet or JSONL file
per competition). Files are optional — if the directory is absent or empty the
endpoints return empty results, so deployments without Shot Maps data are
unaffected.

Shot Maps Open Data: https://github.com/shot-maps/open-data
Licence: Shot Maps Public Data User Agreement (non-commercial, attribution).
"""

from __future__ import annotations

import logging
import os
from typing import Any

import pandas as pd

from ..filters import FilterParams, apply_filters

logger = logging.getLogger("stats.server.shot-maps")

_EVENTS_DIR = os.environ.get(
    "SHOT_MAPS_EVENTS_DIR",
    os.path.join(os.path.dirname(__file__), "..", "..", "..", "data", "events"),
)


def _load_events_file(path: str) -> pd.DataFrame:
    """Load a single events file (Parquet or JSONL)."""
    try:
        if path.endswith(".parquet"):
            return pd.read_parquet(path)
        if path.endswith(".json") or path.endswith(".jsonl"):
            return pd.read_json(path, lines=True)
    except Exception as e:  # pragma: no cover - defensive
        logger.warning("Failed to read %s: %s", path, e)
    return pd.DataFrame()


def load_events() -> pd.DataFrame:
    """Load all event files from ``data/events/`` into one frame.

    Returns an empty frame (with the expected columns) when no event data is
    present, so callers don't need to special-case absence.
    """
    columns = [
        "match_id",
        "team",
        "player_name",
        "type",
        "minute",
        "x",
        "y",
        "xg",
        "body_part",
        "outcome",
    ]
    if not os.path.isdir(_EVENTS_DIR):
        logger.debug("Shot Maps events dir not found: %s", _EVENTS_DIR)
        return pd.DataFrame(columns=columns)

    frames: list[pd.DataFrame] = []
    for fname in sorted(os.listdir(_EVENTS_DIR)):
        fpath = os.path.join(_EVENTS_DIR, fname)
        if not os.path.isfile(fpath):
            continue
        df = _load_events_file(fpath)
        if not df.empty:
            frames.append(df)

    if not frames:
        return pd.DataFrame(columns=columns)

    events = pd.concat(frames, ignore_index=True)
    for col in columns:
        if col not in events.columns:
            events[col] = None
    return events[columns]


def shots_for_match(events: pd.DataFrame, match_id: str) -> list[dict[str, Any]]:
    """Return shot events for a match, with x/y/xg for shot maps."""
    if events is None or events.empty:
        return []
    df = events[
        (events["match_id"].astype(str) == str(match_id)) & (events["type"] == "Shot")
    ]
    if df.empty:
        return []
    out = []
    for _, r in df.iterrows():
        out.append(
            {
                "player_name": r.get("player_name"),
                "team": r.get("team"),
                "minute": r.get("minute"),
                "x": r.get("x"),
                "y": r.get("y"),
                "xg": r.get("xg"),
                "body_part": r.get("body_part"),
                "outcome": r.get("outcome"),
            }
        )
    return out


def match_has_events(events: pd.DataFrame, match_id: str) -> bool:
    """True if any event exists for the match."""
    if events is None or events.empty:
        return False
    return bool((events["match_id"].astype(str) == str(match_id)).any())


_META_COLUMNS = ["match_id", "date", "home_team", "away_team", "tournament", "country"]


def _date_str(value: Any) -> str | None:
    """Normalise a date-like value to YYYY-MM-DD, or None if missing."""
    if value is None or pd.isna(value):
        return None
    return pd.Timestamp(value).strftime("%Y-%m-%d")


def build_match_metadata(
    events: pd.DataFrame,
    squads: pd.DataFrame,
    results: pd.DataFrame,
) -> pd.DataFrame:
    """Map each event ``match_id`` to its match metadata from squads/results.

    Event files only carry match_id, teams and player names. Squads.csv has
    match_date/home_team/away_team, and results.csv has tournament/country.
    The link is made by matching team sets and player overlap, with the score
    from Shot outcomes used to break ties when two matches share teams/players.
    """
    if events is None or events.empty or squads is None or squads.empty:
        return pd.DataFrame(columns=_META_COLUMNS)

    squads = squads.copy()
    squads["_match_date"] = squads["match_date"].map(_date_str)
    squad_players: dict[tuple[str, str, str], frozenset[str]] = {}
    squad_by_teams: dict[frozenset[str], list[tuple[str, str, str]]] = {}
    for (d, h, a), grp in squads.groupby(["_match_date", "home_team", "away_team"]):
        if d is None:
            continue
        key = (d, h, a)
        team_set = frozenset([h, a])
        squad_players[key] = frozenset(grp["player_name"].dropna())
        squad_by_teams.setdefault(team_set, []).append(key)

    result_by_key: dict[tuple[str, frozenset[str]], Any] = {}
    if results is not None and not results.empty:
        for row in results.itertuples(index=False):
            d = _date_str(getattr(row, "date", None))
            if d is None:
                continue
            team_set = frozenset([row.home_team, row.away_team])
            result_by_key[(d, team_set)] = row

    ev = events.copy()
    ev_teams = ev.dropna(subset=["team"]).groupby("match_id")["team"].agg(frozenset)
    named_players = ev[ev["player_name"].notna() & (ev["player_name"] != "")]
    ev_players = named_players.groupby("match_id")["player_name"].agg(frozenset)
    goal_rows = ev[(ev["type"] == "Shot") & (ev["outcome"] == "Goal")]
    goal_counts = goal_rows.groupby(["match_id", "team"]).size().to_dict()

    def goals_for(match_id: Any, team: str) -> int:
        return int(goal_counts.get((match_id, team), 0))

    rows: list[dict[str, Any]] = []
    for match_id in ev["match_id"].dropna().unique():
        teams = ev_teams.get(match_id)
        if not teams:
            continue
        candidates = squad_by_teams.get(teams)
        if not candidates:
            continue
        players = ev_players.get(match_id, frozenset())
        scored = [(len(players & squad_players[c]), c) for c in candidates]
        best = max(score for score, _ in scored)
        tops = [c for score, c in scored if score == best]
        if len(tops) > 1:
            matched = []
            for candidate in tops:
                d, h, a = candidate
                row = result_by_key.get((d, teams))
                if row is None:
                    continue
                if (
                    goals_for(match_id, h) == row.home_score
                    and goals_for(match_id, a) == row.away_score
                ):
                    matched.append(candidate)
            if len(matched) == 1:
                tops = matched
        d, h, a = sorted(tops)[0]
        result_row = result_by_key.get((d, teams))
        rows.append(
            {
                "match_id": match_id,
                "date": pd.Timestamp(d),
                "home_team": h,
                "away_team": a,
                "tournament": getattr(result_row, "tournament", None)
                if result_row is not None
                else None,
                "country": getattr(result_row, "country", None)
                if result_row is not None
                else None,
            }
        )
    return pd.DataFrame(rows, columns=_META_COLUMNS)


def shots_all(
    events: pd.DataFrame,
    filters: FilterParams | None = None,
    squads: pd.DataFrame | None = None,
    results: pd.DataFrame | None = None,
) -> list[dict[str, Any]]:
    """Return all shot events across every match, for an aggregate shot map.

    When ``filters`` are active, shots are restricted to matches whose
    metadata (from squads/results) satisfies the same filter semantics as the
    rest of the API.
    """
    if events is None or events.empty:
        return []
    df = events[events["type"] == "Shot"] if "type" in events.columns else events
    if df.empty:
        return []
    if filters is not None and not filters.is_empty:
        meta = build_match_metadata(events, squads, results)
        if meta.empty:
            return []
        df = df.merge(meta, on="match_id", how="left")
        df = apply_filters(df, filters)
        if df.empty:
            return []
    out = []
    for _, r in df.iterrows():
        out.append(
            {
                "match_id": r.get("match_id"),
                "player_name": r.get("player_name"),
                "team": r.get("team"),
                "minute": r.get("minute"),
                "x": r.get("x"),
                "y": r.get("y"),
                "xg": r.get("xg"),
                "body_part": r.get("body_part"),
                "outcome": r.get("outcome"),
            }
        )
    return out
