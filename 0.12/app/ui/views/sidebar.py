"""Боковая панель: вход тренера, список учеников, загрузка партий; внизу — настройки и авторы."""
import time
from dataclasses import dataclass
from typing import List, Optional

import streamlit as st
from sqlalchemy import select

from app.core.config import settings
from app.db.session import get_db_session
from app.models.chess import Game
from app.services import coach_service
from app.services.chess_analyzer import engine_available
from app.tasks.analysis_tasks import analyze_game_task
from app.tasks.sync_tasks import sync_student_games
from app.ui.i18n import language_switcher, plural, t
from app.ui.theme import appearance_controls, render_svg_html
from app.ui.views.common import esc, flash, render_html, reset_student_state, validation_message


@dataclass
class SidebarState:
    coach: Optional[coach_service.CoachView]
    students: List[coach_service.StudentView]
    student: Optional[coach_service.StudentView]


def render_sidebar() -> SidebarState:
    """Порядок по важности: ученики и загрузка партий сверху, настройки и выход внизу."""
    coach: Optional[coach_service.CoachView] = st.session_state.get("coach")
    students: List[coach_service.StudentView] = []
    student: Optional[coach_service.StudentView] = None

    with st.sidebar:
        render_html(f"""
        <div class="brand">
            <span class="brand-mark" aria-hidden="true"><i></i><i></i><i></i><i></i></span>
            <span class="brand-name">ChessMentor</span>
        </div>
        <p class="brand-sub">{t("app.subtitle")}</p>
        """)

        if not coach:
            # До входа язык нужен сразу, поэтому он виден, а не спрятан в настройках
            with st.container(key="seg_lang"):
                language_switcher()
            _login_forms()
        else:
            students = coach_service.list_students(coach.id)
            student = _students_panel(students)

        _footer(coach)

    return SidebarState(coach=coach, students=students, student=student)


def _footer(coach: Optional[coach_service.CoachView]) -> None:
    """Низ панели: язык и оформление (свёрнуты), кто вошёл, авторы."""
    st.divider()
    with st.expander(t("settings.title") if coach else t("appearance.title")):
        if coach:
            with st.container(key="seg_lang"):
                language_switcher()
        appearance_controls()

    if coach:
        name_col, logout_col = st.columns([3, 2], vertical_alignment="center")
        with name_col:
            render_html(f'<div class="who"><span class="who-name">{esc(coach.full_name)}</span>'
                        f'<span class="who-role">{t("sidebar.coach_role")}</span></div>')
        with logout_col:
            if st.button(t("sidebar.logout"), use_container_width=True, key="logout"):
                st.session_state.pop("coach", None)
                reset_student_state()
                st.rerun()

    _credit()


CLUB_NAME = "Coventry Chess Club"
CLUB_INSTAGRAM = "https://www.instagram.com/chess_cuk/"

# Контурный значок Instagram; цвет берётся из текста (currentColor), поэтому он
# одинаково читается в дневной и вечерней теме.
_INSTAGRAM_ICON = (
    '<svg viewBox="0 0 24 24" width="15" height="15" aria-hidden="true" fill="none" '
    'stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="5"/>'
    '<circle cx="12" cy="12" r="4"/><circle cx="17.5" cy="6.5" r="1.2" fill="currentColor" stroke="none"/></svg>'
)


def _credit() -> None:
    """Подпись внизу боковой панели: кто сделал приложение и ссылка на Instagram клуба."""
    render_svg_html(f"""
    <div class="credit">
        <img class="credit-logo" src="app/static/coventry-chess-club.png" alt="{CLUB_NAME}" width="40" height="40">
        <div>
            <div class="credit-text">{t("credit.made_by", club=f"<b>{CLUB_NAME}</b>")}</div>
            <a class="credit-link" href="{CLUB_INSTAGRAM}" target="_blank" rel="noopener"
               aria-label="{t("credit.instagram")}">{_INSTAGRAM_ICON}<span>@chess_cuk</span></a>
        </div>
    </div>
    """)


def _login_forms() -> None:
    st.subheader(t("login.title"))
    with st.form("login"):
        name = st.text_input(t("login.coach"))
        password = st.text_input(t("login.password"), type="password")
        if st.form_submit_button(t("login.submit"), type="primary", use_container_width=True):
            logged_in = coach_service.authenticate_by_name(name, password)
            if logged_in:
                st.session_state["coach"] = logged_in
                reset_student_state()
                st.rerun()
            st.error(t("login.wrong_password"))

    with st.expander(t("register.title")):
        with st.form("register"):
            new_name = st.text_input(t("register.name"))
            new_password = st.text_input(
                t("login.password"), type="password",
                help=t("register.password_help", n=coach_service.MIN_PASSWORD_LENGTH),
            )
            new_password2 = st.text_input(t("register.password_again"), type="password")
            if st.form_submit_button(t("register.submit"), use_container_width=True):
                if new_password != new_password2:
                    st.error(t("register.mismatch"))
                else:
                    try:
                        st.session_state["coach"] = coach_service.create_coach(new_name, new_password)
                        reset_student_state()
                        flash("success", t("register.done"))
                        st.rerun()
                    except coach_service.ValidationError as exc:
                        st.error(validation_message(exc))


def _students_panel(students: List[coach_service.StudentView]) -> Optional[coach_service.StudentView]:
    """Список учеников (выбор переключает всю страницу) и загрузка партий выбранного."""
    render_html(f'<p class="side-label">{t("sidebar.students", n=len(students))}</p>')
    if not students:
        st.caption(t("sidebar.no_students"))
        return None

    by_id = {s.id: s for s in students}
    ids = list(by_id)
    if st.session_state.get("student_id") not in by_id:
        st.session_state["student_id"] = ids[0]
    with st.container(key="student_list"):
        chosen_id = st.radio(
            t("tab.students"),
            options=ids,
            index=ids.index(st.session_state["student_id"]),
            format_func=lambda sid: by_id[sid].full_name + (f", {by_id[sid].age}" if by_id[sid].age else ""),
            label_visibility="collapsed",
        )
    if chosen_id != st.session_state["student_id"]:
        st.session_state.pop("cached_coach_report", None)
        st.session_state.pop("cached_parent_report", None)
        st.session_state.pop("cached_parent_pdf", None)
    st.session_state["student_id"] = chosen_id
    student = by_id[chosen_id]

    _sync_controls(student)
    return student


def _sync_controls(student: coach_service.StudentView) -> None:
    """Главное действие панели. Пояснение — во всплывающей подсказке кнопки, а не отдельным абзацем."""
    with st.container(key="sync_box"):
        games_count = st.slider(t("sidebar.games_to_load"), min_value=3, max_value=10, value=3)
        if st.button(t("sidebar.sync"), use_container_width=True, type="primary",
                     disabled=not student.accounts, help=t("sidebar.sync_help")):
            _run_sync(student, games_count)
        if not student.accounts:
            st.caption(t("sidebar.no_accounts"))

        if not engine_available():
            render_html(f'<p class="side-note">{t("engine.missing")}</p>')
            with st.expander(t("engine.how")):
                st.caption(t("engine.install", path=settings.STOCKFISH_PATH))

    # Партии, которые движок ещё не проверил (например, Stockfish не был установлен)
    unchecked = _unchecked_game_ids(student.id)
    if unchecked:
        st.caption(t("engine.unchecked", n=len(unchecked)))
        if st.button(t("engine.recheck"), use_container_width=True, disabled=not engine_available()):
            _recheck(unchecked)


def _run_sync(student: coach_service.StudentView, games_count: int) -> None:
    """Загрузка по этапам: скачать партии, затем проверить каждую движком с прогрессом."""
    st.session_state.pop("cached_coach_report", None)
    st.session_state.pop("cached_parent_report", None)
    st.session_state.pop("cached_parent_pdf", None)
    started = time.perf_counter()

    with st.status(t("sync.status", name=student.full_name), expanded=True) as status:
        st.write(t("sync.step_download"))
        # analyze=False: партии только сохраняются, проверяем их ниже по одной, чтобы показывать прогресс
        res = sync_student_games(student_id=student.id, max_games=games_count, analyze=False)
        if res.get("status") == "no_accounts":
            status.update(state="error")
            flash("warning", t("sync.no_accounts"))
            st.rerun()

        new_ids = res.get("queued_games", [])
        st.write(t("sync.step_found", new=res.get("new_games", 0), dup=res.get("skipped_duplicates", 0)))
        if new_ids and engine_available():
            progress = st.progress(0.0)
            for i, game_id in enumerate(new_ids, start=1):
                progress.progress((i - 1) / len(new_ids), text=t("sync.step_check", i=i, n=len(new_ids)))
                analyze_game_task.apply(args=[game_id])
            progress.progress(1.0)
        status.update(label=t("sync.status_done", sec=f"{time.perf_counter() - started:.1f}"), state="complete")

    flash("success", t("sync.done", sec=f"{time.perf_counter() - started:.1f}",
                       new=res.get("new_games", 0), dup=res.get("skipped_duplicates", 0)))
    failed = len(_unchecked_game_ids(student.id, statuses=("failed",)))
    if failed:
        flash("warning", t("sync.analysis_failed", n=plural("games", failed), hint=t("engine.hint")))
    st.rerun()


def _unchecked_game_ids(student_id: str, statuses=("pending", "failed")) -> List[str]:
    with get_db_session() as session:
        return list(session.execute(
            select(Game.id).where(Game.student_profile_id == student_id, Game.analysis_status.in_(statuses))
        ).scalars().all())


def _recheck(game_ids: List[str]) -> None:
    ok = failed = 0
    progress = st.progress(0.0, text=t("engine.recheck_spinner"))
    for i, game_id in enumerate(game_ids, start=1):
        result = analyze_game_task.apply(args=[game_id]).result or {}
        if result.get("status") == "completed":
            ok += 1
        else:
            failed += 1
        progress.progress(i / len(game_ids), text=t("sync.step_check", i=i, n=len(game_ids)))
    flash("success" if not failed else "warning", t("engine.recheck_done", ok=ok, failed=failed))
    st.rerun()
