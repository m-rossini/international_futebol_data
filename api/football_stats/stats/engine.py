"""Query engine — structured query logic for the REST API."""

from typing import Optional

import pandas as pd

from .log import get_logger
from .state import DataState
from .filters import FilterParams, apply_filters
from .analysis import (
    biggest_wins,
    top_scorers,
    team_win_rate,
    team_yearly,
    team_matches_all,
    team_matches_by_year,
    goals_per_year,
    results_metadata,
    goalscorers_metadata,
    shootouts_metadata,
    former_names_metadata,
    team_vs_team,
    teams_list,
    most_teams,
    most_countries,
    most_cities,
    tournaments_list,
    tournament_info,
    tournament_matches,
    season_info,
    cities_list,
    city_info,
    countries_list,
    country_info,
    former_names_list,
    build_player_detail,
    squads_list,
    squad_info,
    load_events,
    shots_for_match,
    shots_all,
    match_has_events,
    yearly_overview,
    yearly_matches,
    _strip_accents,
)
from .analysis.enrich import build_shootout_lookup, mark_shootouts
from .elo import calculate_elo_for_filters, get_latest_elo

logger = get_logger("engine")


class QueryEngine:
    """Wraps a DataState and provides query methods (both NL and structured)."""

    def __init__(self, state: DataState):
        self._state = state

    # ------------------------------------------------------------------
    #  Team name resolution (case-insensitive)
    # ------------------------------------------------------------------

    def _teams_set(self) -> set[str]:
        """Return the full set of known team names from results."""
        return set(self._state.results["home_team"].unique()) | set(
            self._state.results["away_team"].unique()
        )

    def _resolve_team_name(self, name: str) -> str:
        """Find the canonical team name from a case-insensitive input.

        Raises ValueError if no match is found.
        """
        teams = self._teams_set()
        name_key = _strip_accents(name).strip().lower()
        for team in teams:
            if _strip_accents(team).lower() == name_key:
                return team
        raise ValueError(f"Unknown team: '{name}'")

    # ------------------------------------------------------------------
    #  Structured queries (used by REST endpoints)
    # ------------------------------------------------------------------

    def _filtered_results(self, filters: Optional[FilterParams]) -> pd.DataFrame:
        """Return ``self._state.results`` filtered by the given parameters."""
        return apply_filters(self._state.results, filters)

    def _enriched_filtered(self, filters: Optional[FilterParams]) -> pd.DataFrame:
        """Return the cached enriched DataFrame, optionally filtered."""
        if filters is None or filters.is_empty:
            return self._state.enriched
        return apply_filters(self._state.enriched, filters)

    def _no_filters(self, filters: Optional[FilterParams]) -> bool:
        """Return True if no filtering is applied (cache-safe)."""
        return filters is None or filters.is_empty

    def summary(self, filters: Optional[FilterParams] = None) -> dict:
        logger.debug("Computing summary")
        r = self._filtered_results(filters)
        return {
            "results": results_metadata(r),
            "goalscorers": goalscorers_metadata(self._state.goalscorers),
            "shootouts": shootouts_metadata(self._state.shootouts),
            "former_names": former_names_metadata(self._state.former_names),
        }

    def teams(self, filters: Optional[FilterParams] = None) -> list:
        """Return all teams with full aggregate stats + ELO rating/ranking."""
        if self._no_filters(filters):
            logger.debug("Teams list", extra={"source": "cache"})
            result = self._state.cache_teams_list
        else:
            logger.debug("Teams list", extra={"source": "live"})
            result = teams_list(self._filtered_results(filters))
        return self._merge_elo(result, filters)

    def _merge_elo(
        self, teams: list[dict], filters: Optional[FilterParams] = None
    ) -> list[dict]:
        """Add elo_rating and elo_ranking to each team dict.

        When filters are active, ELO is recomputed from the filtered match
        subset so that ratings and rankings reflect the selected scope
        (tournament, date range, countries, etc.).
        """
        if not self._no_filters(filters):
            elo_history = calculate_elo_for_filters(
                self._state.results, filters, elo_config=self._state.elo_config
            )
        else:
            elo_history = self._state.elo_ratings

        if elo_history is None or elo_history.empty:
            for t in teams:
                t["elo_rating"] = None
                t["elo_ranking"] = None
            return teams

        latest = get_latest_elo(elo_history, top_n=500)
        elo_lookup: dict[str, dict] = {}
        for _, row in latest.iterrows():
            elo_lookup[row["team"]] = {
                "elo_rating": round(row["elo_rating"]),
                "elo_ranking": int(row["ranking"]),
            }

        for t in teams:
            elo = elo_lookup.get(t["team"])
            if elo:
                t["elo_rating"] = elo["elo_rating"]
                t["elo_ranking"] = elo["elo_ranking"]
            else:
                t["elo_rating"] = None
                t["elo_ranking"] = None

        return teams

    def team(self, team_name: str, filters: Optional[FilterParams] = None) -> dict:
        logger.debug("Team stats requested: %s", team_name)
        try:
            canonical = self._resolve_team_name(team_name)
        except ValueError:
            return {
                "error": True,
                "message": f"Team '{team_name}' not found in the data.",
            }
        r = self._enriched_filtered(filters)
        result = team_win_rate(r, canonical)
        result["yearly"] = team_yearly(r, canonical)
        result["matches_list"] = team_matches_all(r, canonical)
        # Mark shootouts
        sl = build_shootout_lookup(self._state.shootouts)
        mark_shootouts(result["matches_list"], sl)
        mark_shootouts(result.get("biggest_wins", []), sl)
        mark_shootouts(result.get("worst_defeats", []), sl)
        return result

    def team_matches(
        self, team_name: str, year: int, filters: Optional[FilterParams] = None
    ) -> dict:
        """Return all matches for a given team in a given year."""
        logger.debug("Team matches requested: %s in %d", team_name, year)
        try:
            canonical = self._resolve_team_name(team_name)
        except ValueError:
            return {
                "error": True,
                "message": f"Team '{team_name}' not found in the data.",
            }
        r = self._enriched_filtered(filters)
        matches = team_matches_by_year(r, canonical, year)
        mark_shootouts(matches, build_shootout_lookup(self._state.shootouts))
        return {
            "team": canonical,
            "year": year,
            "matches": len(matches),
            "matches_list": matches,
        }

    def head_to_head(
        self, team1: str, team2: str, filters: Optional[FilterParams] = None
    ) -> dict:
        logger.debug("Head-to-head: %s vs %s", team1, team2)
        try:
            t1 = self._resolve_team_name(team1)
            t2 = self._resolve_team_name(team2)
        except ValueError as e:
            return {"error": True, "message": str(e)}
        result = team_vs_team(self._enriched_filtered(filters), t1, t2)
        # Mark shootouts in match list and biggest wins
        sl = build_shootout_lookup(self._state.shootouts)
        mark_shootouts(result.get("matches_list", []), sl)
        mark_shootouts(result.get(f"{t1}_biggest_wins", []), sl)
        mark_shootouts(result.get(f"{t2}_biggest_wins", []), sl)
        return result

    def most(
        self, stat: str, top_n: int = 20, filters: Optional[FilterParams] = None
    ) -> dict:
        """Top N by stat across all teams, countries, or cities."""
        logger.debug("Most requested: stat=%s top_n=%d", stat, top_n)

        r = self._filtered_results(filters)

        if stat in ("country", "countries"):
            return {"stat": stat, "top_n": top_n, "ranking": most_countries(r, top_n)}
        elif stat in ("city", "cities"):
            return {"stat": stat, "top_n": top_n, "ranking": most_cities(r, top_n)}
        else:
            try:
                ranking = most_teams(r, stat, top_n)
            except ValueError as e:
                return {"error": True, "message": str(e)}
            return {"stat": stat, "top_n": top_n, "ranking": ranking}

    def tournaments(self, filters: Optional[FilterParams] = None) -> list:
        """List all tournaments with comprehensive aggregate stats."""
        if self._no_filters(filters):
            logger.debug("Tournaments list", extra={"source": "cache"})
            return self._state.cache_tournaments_list
        logger.debug("Tournaments list", extra={"source": "live"})
        return tournaments_list(self._filtered_results(filters))

    def tournament(self, name: str, filters: Optional[FilterParams] = None) -> dict:
        """Comprehensive stats for a specific tournament."""
        logger.debug("Tournament info requested: %s", name)
        try:
            return tournament_info(self._enriched_filtered(filters), name)
        except ValueError as e:
            return {"error": True, "message": str(e)}

    def tournament_matches(
        self,
        name: str,
        filters: Optional[FilterParams] = None,
        year: Optional[int] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        """Paginated match list for a tournament."""
        logger.debug("Tournament matches requested: %s", name)
        try:
            result = tournament_matches(
                self._enriched_filtered(filters), name, year, limit, offset
            )
            mark_shootouts(
                result["matches"],
                build_shootout_lookup(self._state.shootouts),
            )
            return result
        except ValueError as e:
            return {"error": True, "message": str(e)}

    def season(
        self, tournament_name: str, year: int, filters: Optional[FilterParams] = None
    ) -> dict:
        """Detailed stats for a specific tournament edition (season)."""
        logger.debug("Season info requested: %s / %d", tournament_name, year)
        try:
            result = season_info(
                self._enriched_filtered(filters), tournament_name, year
            )
            mark_shootouts(
                result.get("matches_list", []),
                build_shootout_lookup(self._state.shootouts),
            )
            return result
        except ValueError as e:
            return {"error": True, "message": str(e)}

    # ------------------------------------------------------------------
    #  City queries
    # ------------------------------------------------------------------

    def cities(self, filters: Optional[FilterParams] = None) -> list:
        """List all cities with comprehensive stats."""
        if self._no_filters(filters):
            logger.debug("Cities list", extra={"source": "cache"})
            return self._state.cache_cities_list
        logger.debug("Cities list", extra={"source": "live"})
        return cities_list(self._filtered_results(filters))

    def city(self, name: str, filters: Optional[FilterParams] = None) -> dict:
        """Comprehensive stats for a specific city."""
        logger.debug("City info requested: %s", name)
        try:
            result = city_info(self._enriched_filtered(filters), name)
        except ValueError as e:
            return {"error": True, "message": str(e)}
        mark_shootouts(
            result.get("matches_list", []),
            build_shootout_lookup(self._state.shootouts),
        )
        return result

    # ------------------------------------------------------------------
    #  Country queries
    # ------------------------------------------------------------------

    def countries(self, filters: Optional[FilterParams] = None) -> list:
        """List all countries with comprehensive stats."""
        if self._no_filters(filters):
            logger.debug("Countries list", extra={"source": "cache"})
            return self._state.cache_countries_list
        logger.debug("Countries list", extra={"source": "live"})
        return countries_list(self._filtered_results(filters))

    def country(self, name: str, filters: Optional[FilterParams] = None) -> dict:
        """Comprehensive stats for a specific country."""
        logger.debug("Country info requested: %s", name)
        try:
            return country_info(self._enriched_filtered(filters), name)
        except ValueError as e:
            return {"error": True, "message": str(e)}

    # ------------------------------------------------------------------
    #  Former names queries
    # ------------------------------------------------------------------

    def former_names(self) -> list:
        """List current → former team name chains with date ranges."""
        logger.debug("Former names list", extra={"source": "live"})
        return former_names_list(self._state.former_names)

    # ------------------------------------------------------------------
    #  Player queries
    # ------------------------------------------------------------------

    def players(self, filters: Optional[FilterParams] = None) -> list:
        """List all player entities derived from goalscorers.csv."""
        logger.debug("Players list", extra={"source": "cache"})
        return self._state.cache_players_list

    def player(self, name: str, filters: Optional[FilterParams] = None) -> dict:
        """Comprehensive stats for a specific player."""
        logger.debug("Player info requested: %s", name)
        try:
            return build_player_detail(self._state.goalscorers, name)
        except ValueError as e:
            return {"error": True, "message": str(e)}

    # ------------------------------------------------------------------
    #  Squad queries
    # ------------------------------------------------------------------

    def squad_matches(self, filters: Optional[FilterParams] = None) -> list:
        """List matches that have squad data."""
        logger.debug("Squad matches list", extra={"source": "live"})
        df = self._state.squads
        if filters is not None and filters.teams:
            wanted = set(filters.teams)
            df = df[df["home_team"].isin(wanted) | df["away_team"].isin(wanted)]
        return squads_list(df)

    def squad(
        self,
        match_date: str,
        home_team: str,
        away_team: str,
        filters: Optional[FilterParams] = None,
    ) -> dict:
        """Squad detail for a specific match."""
        logger.debug(
            "Squad info requested: %s %s vs %s", match_date, home_team, away_team
        )
        try:
            return squad_info(self._state.squads, match_date, home_team, away_team)
        except ValueError as e:
            return {"error": True, "message": str(e)}

    # ------------------------------------------------------------------
    #  ShotMaps event queries
    # ------------------------------------------------------------------

    def shot_maps_events(self, filters: Optional[FilterParams] = None) -> dict:
        """Load ShotMaps events and return shot data availability."""
        logger.debug("ShotMaps events requested", extra={"source": "live"})
        events = load_events()
        return {
            "matches_with_events": int(
                events["match_id"].nunique() if not events.empty else 0
            ),
            "total_events": int(len(events)) if not events.empty else 0,
            "shots": int((events["type"] == "Shot").sum() if not events.empty else 0),
        }

    def shot_maps_shots(
        self, match_id: str, filters: Optional[FilterParams] = None
    ) -> dict:
        """Return shot events for a specific match (shot map data)."""
        logger.debug("ShotMaps shots requested: %s", match_id)
        events = load_events()
        if not match_has_events(events, match_id):
            return {"error": True, "message": f"No event data for match {match_id}."}
        shots = shots_for_match(events, match_id)
        return {
            "match_id": match_id,
            "shots": shots,
            "total_shots": len(shots),
        }

    def shot_maps_all_shots(self, filters: Optional[FilterParams] = None) -> dict:
        """Return all shot events across every match (aggregate shot map)."""
        logger.debug("ShotMaps all shots requested", extra={"source": "live"})
        events = load_events()
        shots = shots_all(events, filters, self._state.squads, self._state.results)
        return {
            "match_id": "all",
            "shots": shots,
            "total_shots": len(shots),
        }

    # ------------------------------------------------------------------
    #  Year queries
    # ------------------------------------------------------------------

    def years(self, filters: Optional[FilterParams] = None) -> list:
        """List all years with aggregate stats."""
        logger.debug("Years overview requested")
        return yearly_overview(self._filtered_results(filters))

    def year_detail(self, year: int, filters: Optional[FilterParams] = None) -> dict:
        """Comprehensive stats for a specific year."""
        logger.debug("Year detail requested: %d", year)
        overview = yearly_overview(self._filtered_results(filters))
        match = next((r for r in overview if r["year"] == year), None)
        if match is None:
            return {"error": True, "message": f"Year {year} not found in the data."}
        match["matches_list"] = yearly_matches(year, self._filtered_results(filters))
        return match

    def top_scorers(self, top_n: int = 20) -> dict:
        logger.debug("Top %d scorers requested", top_n)
        return top_scorers(self._state.goalscorers, top_n).to_dict()

    def biggest_wins(
        self, top_n: int = 10, filters: Optional[FilterParams] = None
    ) -> list:
        logger.debug("Top %d biggest wins requested", top_n)
        return biggest_wins(self._enriched_filtered(filters), top_n)

    def goals_per_year(
        self,
        sort_by: str = "goals",
        order: str = "desc",
        filters: Optional[FilterParams] = None,
    ) -> list:
        logger.debug("Goals per year requested (sort_by=%s, order=%s)", sort_by, order)
        return goals_per_year(
            self._enriched_filtered(filters), sort_by=sort_by, order=order
        )

    def match_goalscorers(self, date: str, home_team: str, away_team: str) -> dict:
        """Return goalscorers and shootout info for a specific match."""
        logger.debug("Match goalscorers: %s %s vs %s", date, home_team, away_team)

        ts = pd.Timestamp(date)

        # Goalscorers for this match
        gs = self._state.goalscorers
        mask = (
            (gs["date"] == ts)
            & (gs["home_team"] == home_team)
            & (gs["away_team"] == away_team)
        )
        scorers_df = gs.loc[
            mask, ["team", "scorer", "minute", "own_goal", "penalty"]
        ].copy()
        scorers_df = scorers_df.sort_values("minute")
        scorers = scorers_df.to_dict(orient="records")
        # Convert minute to int for clean JSON
        for s in scorers:
            s["minute"] = int(s["minute"]) if pd.notna(s["minute"]) else None
            s["own_goal"] = bool(s["own_goal"])
            s["penalty"] = bool(s["penalty"])

        # Shootout info
        shootouts = self._state.shootouts
        s_mask = (
            (shootouts["date"] == ts)
            & (shootouts["home_team"] == home_team)
            & (shootouts["away_team"] == away_team)
        )
        shootout_info = None
        if s_mask.any():
            s_row = shootouts.loc[s_mask].iloc[0]
            shootout_info = {
                "winner": s_row.get("winner"),
                "first_shooter": s_row.get("first_shooter") or None,
            }

        # Match info from results
        results = self._state.results
        r_mask = (
            (results["date"] == ts)
            & (results["home_team"] == home_team)
            & (results["away_team"] == away_team)
        )
        if r_mask.any():
            r_row = results.loc[r_mask].iloc[0]
            return {
                "date": date,
                "home_team": home_team,
                "away_team": away_team,
                "home_score": int(r_row["home_score"]),
                "away_score": int(r_row["away_score"]),
                "tournament": r_row.get("tournament"),
                "city": r_row.get("city"),
                "country": r_row.get("country"),
                "scorers": scorers,
                "shootout": shootout_info,
            }

        # Fallback if match not found in results (shouldn't happen)
        return {
            "date": date,
            "home_team": home_team,
            "away_team": away_team,
            "scorers": scorers,
            "shootout": shootout_info,
        }
