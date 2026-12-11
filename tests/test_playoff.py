import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from models import Game
from playoff import Playoff, Series

game = lambda d, h, a, hg, ag: Game(d, h, a, hg, ag)


def test_series_winner_by_wins_then_goals():
    assert Series([game("1", "A", "B", 1, 0), game("2", "B", "A", 3, 0), game("3", "A", "B", 2, 2)]).result() == ("B", "A")  # 1-1 in wins, B ahead on goals
    assert Series([game("1", "A", "B", 1, 0), game("2", "B", "A", 1, 0)]).result() is None  # level on both
    assert Series([game("1", "Brynäs IF", "MODO Hockey", 0, 1)]).result() == ("MODO Hockey", "Brynäs IF")


def test_final_is_the_last_series_between_teams_that_have_not_lost():
    bronze = [game("1", "A", "C", 3, 1), game("1", "B", "D", 1, 2), game("2", "A", "D", 4, 0), game("3", "C", "B", 5, 0)]
    assert Playoff(bronze).final() == ("A", "D")  # C-B is the bronze match: both lost their semifinals


def test_final_ignores_unnamed_games_and_handles_no_games():
    assert Playoff([]).final() is None and Playoff([game("1", None, None, 1, 0)]).final() is None
    assert Playoff([game("1", "A", "A", 1, 0), game("2", "A", "B", 1, 0)]).final() == ("A", "B")
