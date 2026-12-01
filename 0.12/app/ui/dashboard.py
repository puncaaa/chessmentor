"""ChessMentor: веб-приложение для шахматного тренера (Streamlit).

Запуск из корня проекта:
    streamlit run app/ui/dashboard.py

Этот файл только собирает страницу: тема, язык, боковая панель, шапка и
вкладки. Содержимое каждой вкладки — в модулях app/ui/views/.
"""
import os
import sys
from typing import Dict, List

import streamlit as st
from sqlalchemy import select

# Корень проекта в sys.path, чтобы работал импорт app.* при запуске через streamlit
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

# Задачи Celery выполняются прямо внутри приложения (без отдельного воркера и Redis)
from app.tasks.celery_app import celery_app

celery_app.conf.update(
    task_always_eager=True,
    task_eager_propagates=True,
    broker_url="memory://",
    result_backend="cache+memory://",
)

from app.db.session import get_db_session, init_db
from app.models.chess import ChessErrorEvent, Game
from app.ui.charts import rating_summary
from app.ui.i18n import init_language, t
from app.ui.theme import init_appearance, inject_theme
from app.ui.views import games_tab, progress_tab, reports_tab, students_tab
from app.ui.views.common import PageContext, accounts_label, age_label, esc, render_html, show_flash
from app.ui.views.sidebar import render_sidebar

st.set_page_config(page_title="ChessMentor", page_icon="♞", layout="wide", initial_sidebar_state="expanded")
init_language()
init_appearance()
inject_theme()


@st.cache_resource
def _init_db_once() -> bool:
    """Таблицы и миграции проверяются один раз за запуск сервера, а не при каждом клике."""
    init_db()
    return True


_init_db_once()


def load_games(student_id: str) -> PageContext:
    """Партии ученика (новые сверху) и найденные в них ошибки."""
    with get_db_session() as session:
        games: List[Game] = list(session.execute(
            select(Game).where(Game.student_profile_id == student_id).order_by(Game.played_at.desc())
        ).scalars().all())
        errors: List[ChessErrorEvent] = list(session.execute(
            select(ChessErrorEvent)
            .where(ChessErrorEvent.student_profile_id == student_id)
            .order_by(ChessErrorEvent.ply_number.asc())
        ).scalars().all()) if games else []

    by_game: Dict[str, List[ChessErrorEvent]] = {}
    for err in errors:
        by_game.setdefault(err.game_id, []).append(err)
    return PageContext(coach=None, students=[], student=None, games=games, errors_by_game=by_game, all_errors=errors)


def page_header(ctx: PageContext) -> None:
    """Имя ученика крупно, под ним одна строка фактов; рейтинг справа.

    Итоговые цифры (очки, точность) живут на вкладке «Прогресс», здесь их не дублируем.
    """
    if ctx.student:
        details = [d for d in (age_label(ctx.student.age), accounts_label(ctx.student.accounts)) if d]
        render_html(f"""
        <header class="head">
            <div class="head-main">
                <h1 class="display">{esc(ctx.student.full_name)}</h1>
                <p class="head-meta">{" · ".join(details)}</p>
            </div>
            {rating_summary(ctx.games)}
        </header>
        """)
    else:
        render_html(f"""
        <header class="head">
            <div class="head-main">
                <h1 class="display">{esc(ctx.coach.full_name)}</h1>
                <p class="head-meta">{t("head.coach_empty")}</p>
            </div>
        </header>
        """)


def welcome_screen() -> None:
    """Экран до входа: заголовок, одна строка о том, где войти, и три коротких пункта."""
    items = "".join(
        f'<li><span class="welcome-n num">{i}</span>'
        f'<div><h3>{t(key + ".title")}</h3><p>{t(key + ".body")}</p></div></li>'
        for i, key in enumerate(("feat.games", "feat.progress", "feat.reports"), start=1)
    )
    render_html(f"""
    <section class="welcome">
        <h1 class="display">{t("welcome.title")}</h1>
        <p class="lead">{t("welcome.meta")}</p>
        <ol class="welcome-list">{items}</ol>
    </section>
    """)


def main() -> None:
    state = render_sidebar()

    if not state.coach:
        welcome_screen()
        return

    ctx = load_games(state.student.id) if state.student else PageContext(coach=None, students=[], student=None)
    ctx.coach, ctx.students, ctx.student = state.coach, state.students, state.student

    page_header(ctx)
    show_flash()

    tab_games, tab_progress, tab_reports, tab_students = st.tabs(
        [t("tab.games"), t("tab.progress"), t("tab.reports"), t("tab.students")]
    )
    with tab_games:
        games_tab.render(ctx)
    with tab_progress:
        progress_tab.render(ctx)
    with tab_reports:
        reports_tab.render(ctx)
    with tab_students:
        students_tab.render(ctx)


main()
