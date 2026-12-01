"""Тесты аналитики: слепые зоны, индекс тильта, навыки для родителей."""
from datetime import datetime, timedelta
from types import SimpleNamespace

from app.services import insights


def _game(minutes, accuracy, result="1-0", color="white", blunders=0):
    return SimpleNamespace(
        played_at=datetime(2026, 11, 1, 18, 0) + timedelta(minutes=minutes),
        accuracy_score=accuracy, result=result, student_color=color,
        blunders_count=blunders, analysis_status="completed",
    )


def _error(tag="hanging_piece", phase="middlegame", uci="e2e4", time_trouble=False):
    return SimpleNamespace(tactical_tag=tag, phase=phase, played_move_uci=uci, is_time_trouble=time_trouble)


def test_outcome_for_both_colours():
    assert insights.outcome_for("1-0", "white") == "win"
    assert insights.outcome_for("1-0", "black") == "loss"
    assert insights.outcome_for("1/2-1/2", "black") == "draw"


def test_blind_spots_grid_flanks_and_top_cell():
    errors = [
        _error("hanging_piece", "middlegame", "g1f3"),
        _error("hanging_piece", "middlegame", "h2h3", time_trouble=True),
        _error("missed_fork", "opening", "b1c3"),
    ]
    spots = insights.blind_spots(errors)
    assert spots.total == 3 and spots.time_trouble == 1
    assert spots.flanks == {"queenside": 1, "center": 0, "kingside": 2}
    assert spots.themes[0] == "hangingPiece"
    assert spots.top == ("hangingPiece", "middlegame", 2)


def test_tilt_needs_enough_games():
    games = [_game(0, 80, result="0-1"), _game(30, 60)]
    assert insights.tilt_index(games).status == "not_enough"


def test_tilt_measures_drop_after_loss_within_a_session():
    games = [
        _game(0, 85, result="0-1"), _game(20, 70, result="0-1"), _game(40, 66),   # сессия 1
        _game(600, 88), _game(620, 84),                                         # сессия 2 (через 10 часов)
    ]
    report = insights.tilt_index(games)
    assert report.status == "ok" and report.sessions == 2
    assert report.after_loss_games == 2 and report.baseline_games == 3
    assert report.after_loss_accuracy == 68.0 and report.baseline_accuracy == 85.7
    assert report.level == "high"


def test_blunder_streak_counts_consecutive_games():
    games = [_game(0, 80, blunders=1), _game(10, 80, blunders=2), _game(20, 80), _game(30, 80, blunders=1)]
    assert insights.tilt_index(games).longest_blunder_streak == 2


def test_parent_skills_levels_and_missing_data():
    games = [_game(0, 90, blunders=0), _game(30, 80, blunders=1), _game(60, 85, blunders=0)]
    errors = [_error(phase="opening"), _error(time_trouble=True)]
    skills = {s.key: s for s in insights.parent_skills(games, errors)}
    assert skills["attention"].value == 0.3 and skills["attention"].level == "strong"
    assert skills["time"].value == 50 and skills["time"].level == "growing"
    assert skills["consistency"].value == 4.1 and skills["consistency"].level == "strong"
    assert skills["preparation"].value == 0.3

    few = {s.key: s for s in insights.parent_skills(games[:2], [])}
    assert few["consistency"].level is None  # меньше трёх партий — не судим о стабильности
