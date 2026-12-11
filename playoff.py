"""Who won a playoff final, from the games of a playoff (works for shl.se's game list and Swehockey's)."""
from collections import defaultdict
from typing import Iterable

from models import Game


class Series:
    """The games between one pair of teams."""

    def __init__(self, games: Iterable[Game]) -> None:
        self.games = list(games)

    @property
    def last_date(self) -> str:
        return max(g.date for g in self.games)

    def result(self) -> tuple[str, str] | None:
        """(winner, loser): most wins, then goal difference; None when level."""
        wins: dict[str, int] = defaultdict(int)
        diff: dict[str, int] = defaultdict(int)
        for g in self.games:
            for team in (g.home, g.away):
                diff[team] += g.margin(team)
                wins[team] += g.margin(team) > 0
        a, b = sorted(wins, key=lambda t: (wins[t], diff[t]), reverse=True)
        return None if (wins[a], diff[a]) == (wins[b], diff[b]) else (a, b)


class Playoff:
    def __init__(self, games: Iterable[Game]) -> None:
        by_pair: dict[frozenset, list[Game]] = defaultdict(list)
        for g in games:
            if g.named:
                by_pair[frozenset((g.home, g.away))].append(g)
        self.series = {pair: Series(gs) for pair, gs in by_pair.items()}

    def final(self) -> tuple[str, str] | None:
        """(winner, loser) of the final: the last series between two teams that had not lost an earlier series, so a bronze
        match played after the final (SHL 1975/76) is not taken for it. None without games or when the final is level."""
        lost: set[str] = set()
        final = None
        for pair, series in sorted(self.series.items(), key=lambda kv: kv[1].last_date):
            result = series.result()
            if not pair & lost:
                final = result
            if result:
                lost.add(result[1])
        return final
