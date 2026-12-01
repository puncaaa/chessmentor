"""Аналитика поверх уже проверенных партий: слепые зоны, тильт, навыки для родителей.

Модуль не зависит от Streamlit и ничего не выдумывает: все цифры считаются
из партий (Game) и найденных ошибок (ChessErrorEvent). Когда данных мало
для честного вывода, функции так и говорят (status="not_enough"),
а не подставляют значения.
"""
from dataclasses import dataclass, field
from datetime import timedelta
from statistics import mean, pstdev
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from app.services.puzzle_service import PuzzleGeneratorService

PHASES = ("opening", "middlegame", "endgame")
FLANKS = ("queenside", "center", "kingside")


# ---------------------------------------------------------------------------
# Общее
# ---------------------------------------------------------------------------
def outcome_for(result: Optional[str], student_color: Optional[str]) -> str:
    """Исход партии для ученика: 'win', 'loss' или 'draw' (единое место для этой логики)."""
    res = result or "*"
    if (student_color == "white" and res == "1-0") or (student_color == "black" and res == "0-1"):
        return "win"
    if (student_color == "white" and res == "0-1") or (student_color == "black" and res == "1-0"):
        return "loss"
    return "draw"


def theme_slug(tactical_tag: Optional[str]) -> str:
    """Тема ошибки в терминах задач Lichess (hangingPiece, fork, ...)."""
    return PuzzleGeneratorService.get_theme_info(tactical_tag or "tactical_blunder")["theme"]


def _analysed(games: Iterable) -> list:
    """Партии, которые проверил движок, по времени (старые первыми)."""
    done = [g for g in games if g.analysis_status == "completed" and g.accuracy_score is not None and g.played_at]
    return sorted(done, key=lambda g: g.played_at)


# ---------------------------------------------------------------------------
# 1. Карта слепых зон
# ---------------------------------------------------------------------------
def flank_of(uci: Optional[str]) -> Optional[str]:
    """Фланг по полю, куда пошла фигура: a–c ферзевый, d–e центр, f–h королевский."""
    if not uci or len(uci) < 4:
        return None
    file = uci[2]
    if file in "abc":
        return "queenside"
    if file in "de":
        return "center"
    if file in "fgh":
        return "kingside"
    return None


@dataclass
class BlindSpots:
    total: int
    grid: Dict[str, Dict[str, int]]          # тема -> стадия -> число ошибок
    themes: List[str]                        # темы по убыванию числа ошибок
    flanks: Dict[str, int]
    time_trouble: int
    top: Optional[Tuple[str, str, int]]      # (тема, стадия, число) — самая «горячая» клетка


def blind_spots(errors: Sequence) -> BlindSpots:
    """Где ошибки собираются: тема × стадия, фланги доски, цейтнот."""
    grid: Dict[str, Dict[str, int]] = {}
    flanks = {f: 0 for f in FLANKS}
    time_trouble = 0
    for e in errors:
        slug = theme_slug(e.tactical_tag)
        phase = e.phase if e.phase in PHASES else "middlegame"
        grid.setdefault(slug, {p: 0 for p in PHASES})[phase] += 1
        flank = flank_of(e.played_move_uci)
        if flank:
            flanks[flank] += 1
        if e.is_time_trouble:
            time_trouble += 1

    themes = sorted(grid, key=lambda s: -sum(grid[s].values()))
    cells = [(s, p, n) for s in grid for p, n in grid[s].items() if n]
    top = max(cells, key=lambda c: c[2]) if cells else None
    return BlindSpots(total=len(errors), grid=grid, themes=themes, flanks=flanks, time_trouble=time_trouble, top=top)


# ---------------------------------------------------------------------------
# 2. Индекс тильта
# ---------------------------------------------------------------------------
SESSION_GAP = timedelta(hours=2)   # партии с перерывом меньше двух часов — одна сессия
MIN_SAMPLES = 2                    # меньше двух партий в группе — вывод не делаем


@dataclass
class TiltReport:
    status: str                         # "ok" | "not_enough"
    level: Optional[str] = None         # "low" | "moderate" | "high"
    drop: Optional[float] = None        # насколько точность ниже после поражения (в процентных пунктах)
    after_loss_accuracy: Optional[float] = None
    baseline_accuracy: Optional[float] = None
    after_loss_games: int = 0
    baseline_games: int = 0
    longest_blunder_streak: int = 0     # подряд идущие партии, где был хотя бы один зевок
    sessions: int = 0


def tilt_index(games: Sequence) -> TiltReport:
    """Падает ли точность в следующей партии той же сессии после поражения.

    Сравниваются две группы проверенных движком партий: сыгранные сразу после
    поражения (в той же сессии) и все остальные. Если в любой группе меньше
    MIN_SAMPLES партий, возвращается status="not_enough".
    """
    ordered = _analysed(games)
    after_loss: List[float] = []
    baseline: List[float] = []
    sessions = 0
    streak = longest = 0
    previous = None

    for g in ordered:
        same_session = previous is not None and g.played_at - previous.played_at <= SESSION_GAP
        if not same_session:
            sessions += 1
        accuracy = float(g.accuracy_score)
        if same_session and outcome_for(previous.result, previous.student_color) == "loss":
            after_loss.append(accuracy)
        else:
            baseline.append(accuracy)

        streak = streak + 1 if (g.blunders_count or 0) > 0 else 0
        longest = max(longest, streak)
        previous = g

    report = TiltReport(status="not_enough", after_loss_games=len(after_loss), baseline_games=len(baseline),
                        longest_blunder_streak=longest, sessions=sessions)
    if len(after_loss) < MIN_SAMPLES or len(baseline) < MIN_SAMPLES:
        return report

    report.status = "ok"
    report.after_loss_accuracy = round(mean(after_loss), 1)
    report.baseline_accuracy = round(mean(baseline), 1)
    report.drop = round(report.baseline_accuracy - report.after_loss_accuracy, 1)
    report.level = "high" if report.drop >= 8 else ("moderate" if report.drop >= 3 else "low")
    return report


# ---------------------------------------------------------------------------
# 3. Навыки для родителей
# ---------------------------------------------------------------------------
@dataclass
class Skill:
    key: str                # attention | time | consistency | preparation
    level: Optional[str]    # "strong" | "steady" | "growing"; None — мало данных
    value: Optional[float]  # число, по которому выставлен уровень
    params: Dict[str, object] = field(default_factory=dict)


def _level(value: float, strong: float, steady: float) -> str:
    """Чем меньше значение, тем лучше: ≤ strong — сильная сторона, ≤ steady — ровно, иначе — растём."""
    if value <= strong:
        return "strong"
    if value <= steady:
        return "steady"
    return "growing"


def parent_skills(games: Sequence, errors: Sequence) -> List[Skill]:
    """Шахматные показатели, переведённые в учебные навыки.

    Пороги — простые правила, а не норма для возраста; интерфейс так и пишет.
    - внимательность: зевков на партию;
    - планирование времени: доля ошибок в цейтноте;
    - стабильность: разброс точности между партиями (нужно ≥ 3 партии);
    - подготовка: ошибок в дебюте на партию.
    """
    analysed = _analysed(games)
    n = len(analysed)
    skills: List[Skill] = []

    if n:
        blunders_per_game = round(sum(g.blunders_count or 0 for g in analysed) / n, 1)
        skills.append(Skill("attention", _level(blunders_per_game, 0.5, 1.5), blunders_per_game,
                            {"value": blunders_per_game}))
    else:
        skills.append(Skill("attention", None, None))

    if errors:
        tt_share = round(100 * sum(1 for e in errors if e.is_time_trouble) / len(errors))
        skills.append(Skill("time", _level(tt_share, 15, 35), tt_share, {"value": tt_share}))
    elif n:
        skills.append(Skill("time", "strong", 0, {"value": 0}))
    else:
        skills.append(Skill("time", None, None))

    if n >= 3:
        spread = round(pstdev(float(g.accuracy_score) for g in analysed), 1)
        skills.append(Skill("consistency", _level(spread, 6, 12), spread, {"value": spread}))
    else:
        skills.append(Skill("consistency", None, None))

    if n:
        opening_per_game = round(sum(1 for e in errors if e.phase == "opening") / n, 1)
        skills.append(Skill("preparation", _level(opening_per_game, 0.5, 1.5), opening_per_game,
                            {"value": opening_per_game}))
    else:
        skills.append(Skill("preparation", None, None))
    return skills
