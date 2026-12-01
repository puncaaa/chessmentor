"""Общие помощники для вкладок дашборда: контекст страницы, мелкие HTML-блоки, сообщения."""
import html
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import streamlit as st

from app.models.chess import ChessErrorEvent, Game
from app.services import coach_service
from app.services.insights import outcome_for
from app.ui.i18n import plural, t


@dataclass
class PageContext:
    """Всё, что нужно вкладкам: кто вошёл, какой ученик выбран и его партии."""
    coach: coach_service.CoachView
    students: List[coach_service.StudentView]
    student: Optional[coach_service.StudentView]
    games: List[Game] = field(default_factory=list)
    errors_by_game: Dict[str, List[ChessErrorEvent]] = field(default_factory=dict)
    all_errors: List[ChessErrorEvent] = field(default_factory=list)

    @property
    def student_name(self) -> str:
        return self.student.full_name if self.student else ""


def render_html(markup: str) -> None:
    """HTML без обработки Markdown (st.html). Для SVG используйте theme.render_svg_html."""
    st.html(markup)


def esc(value) -> str:
    """Экранирование всего, что пришло извне: имена, ники, тексты отчётов."""
    return html.escape(str(value)) if value is not None else ""


def note_box(kind: str, title: str, body: str = "") -> str:
    """Блок-подсказка: kind = 'good' | 'bad' | 'info'. title и body — уже готовый HTML."""
    body_html = f"<div>{body}</div>" if body else ""
    return f'<div class="note-box note-{kind}"><div class="title">{title}</div>{body_html}</div>'


# ---------- Результат партии ----------
def game_outcome(game: Game) -> str:
    """Исход партии с точки зрения ученика: 'win', 'loss' или 'draw'."""
    return outcome_for(game.result, game.student_color)


def result_text(game: Game) -> str:
    return (game.result or "*").replace("1/2", "½").replace("-", "–")


# ---------- Ученик ----------
def age_label(age: Optional[int]) -> str:
    return plural("years", age) if age else ""


def accounts_label(accounts: Dict[str, str]) -> str:
    if not accounts:
        return t("head.no_accounts")
    return ", ".join(f"{t('platform.' + p)}: {esc(u)}" for p, u in accounts.items())


def validation_message(exc: coach_service.ValidationError) -> str:
    """Текст ошибки ввода на текущем языке."""
    return t(f"err.{exc.code}", **exc.params)


# ---------- Сообщения, переживающие st.rerun() ----------
def flash(kind: str, text: str) -> None:
    """kind: 'success' | 'warning' | 'info'. Сообщения копятся до следующего показа."""
    st.session_state.setdefault("flash", []).append((kind, text))


def show_flash() -> None:
    for kind, text in st.session_state.pop("flash", []):
        {"success": st.success, "warning": st.warning}.get(kind, st.info)(text)


def reset_student_state() -> None:
    for key in ("student_id", "cached_coach_report", "cached_parent_report", "cached_parent_pdf"):
        st.session_state.pop(key, None)


# ---------- Понятные объяснения ----------
def metrics_help() -> None:
    """Раскрывающаяся подсказка: что значат точность, сантипешки и знаки ошибок."""
    with st.expander(t("help.title")):
        st.markdown(t("help.body"))


def getting_started(ctx: "PageContext") -> None:
    """Три шага для нового тренера; выполненные шаги отмечены."""
    has_student = bool(ctx.students)
    has_account = bool(ctx.student and ctx.student.accounts)
    has_games = bool(ctx.games)
    steps = [(t("steps.add"), has_student), (t("steps.link"), has_account), (t("steps.load"), has_games)]
    done_mark = f"<em>{t('steps.done')}</em>"
    items = "".join(
        f'<li class="{"done" if done else ""}"><span>{text}</span>{done_mark if done else ""}</li>'
        for text, done in steps
    )
    render_html(f'<section class="steps"><h4 class="section-title">{t("steps.title")}</h4><ol>{items}</ol></section>')


# ---------- Итоговые цифры (шапка и вкладка «Прогресс») ----------
@dataclass
class Summary:
    total: int
    wins: int
    draws: int
    losses: int
    score_pct: Optional[float]
    avg_accuracy: Optional[float]   # None, если ни одна партия не проверена движком
    avg_acpl: Optional[int]


def summarize(games: List[Game]) -> Summary:
    outcomes = [game_outcome(g) for g in games]
    wins, draws, losses = outcomes.count("win"), outcomes.count("draw"), outcomes.count("loss")
    total = len(games)
    analysed = [g for g in games if g.analysis_status == "completed" and g.accuracy_score is not None]
    return Summary(
        total=total, wins=wins, draws=draws, losses=losses,
        score_pct=round((wins + 0.5 * draws) / total * 100, 1) if total else None,
        avg_accuracy=round(sum(float(g.accuracy_score) for g in analysed) / len(analysed), 1) if analysed else None,
        avg_acpl=int(sum(g.acpl or 0 for g in analysed) / len(analysed)) if analysed else None,
    )


# ---------- Аватар с инициалами ----------
def initials(name: str) -> str:
    parts = [p for p in (name or "").split() if p]
    return "".join(p[0] for p in parts[:2]).upper() or "?"


def avatar(name: str) -> str:
    """Кружок с инициалами. Один нейтральный цвет: цвет на странице оставлен для смысла (ошибки, выбор)."""
    return f'<span class="avatar" aria-hidden="true">{esc(initials(name))}</span>'


# ---------- PDF с задачами: один раз на набор ошибок ----------
@st.cache_data(show_spinner=False, max_entries=16)
def _worksheet_cached(key: tuple, student_name: str, _errors: list, _games: list) -> bytes:
    """Ключ кэша — id ученика, партий и ошибок; сами объекты базы (с «_») не хэшируются."""
    from app.services.worksheet_generator import WorksheetPDFGenerator
    return WorksheetPDFGenerator.generate_worksheet(
        student_name=student_name, error_events=_errors, games=_games, max_puzzles=4,
    )


def worksheet_pdf(ctx: "PageContext") -> bytes:
    """PDF с задачами из ошибок ученика. Собирается один раз и переиспользуется
    на вкладках «Партии» и «Отчёты» (раньше — дважды на каждое обновление)."""
    key = (
        ctx.student.id if ctx.student else "",
        tuple(g.id for g in ctx.games),
        tuple(e.id for e in ctx.all_errors),
    )
    return _worksheet_cached(key, ctx.student_name, ctx.all_errors, ctx.games)
