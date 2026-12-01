"""Вкладка «Отчёты»: разбор для тренера и письмо для родителей, PDF-файлы."""
from typing import Any, Dict, List

import streamlit as st

from app.services.llm_reporter import (
    GameMetricsAggregator, LLMReporterService, describe_period, games_to_aggregator_input,
)
from app.services.pdf_generator import PDFReportGenerator
from app.services.insights import parent_skills
from app.services.puzzle_service import PuzzleGeneratorService
from app.ui.i18n import current_language, t, theme_text
from app.ui.theme import rich_text
from app.ui.views.common import PageContext, note_box, render_html, worksheet_pdf
from app.ui.views.insights_view import skill_line, skills_card

# Цвет частоты по серьёзности паттерна: красный — только для настоящих проблем
_SEVERITY_TONE = {"critical": "bad", "moderate": "warn", "minor": "muted"}

ROLE_COACH = "coach"
ROLE_PARENT = "parent"


def render(ctx: PageContext) -> None:
    col_title, col_role = st.columns([6, 4], vertical_alignment="bottom")
    with col_title:
        st.markdown(f"### {t('reports.title')}")
        st.caption(t("reports.caption"))
    with col_role:
        role = st.radio(
            t("reports.audience"),
            options=[ROLE_COACH, ROLE_PARENT],
            format_func=lambda r: t("reports.for_coach") if r == ROLE_COACH else t("reports.for_parents"),
            horizontal=True,
            label_visibility="collapsed",
        )

    # В отчёт идут только партии, проверенные движком: за остальные чисел нет
    report_input = games_to_aggregator_input(ctx.games)
    if not report_input:
        render_html(note_box("info", t("reports.empty_title"), t("reports.empty_body")))
        return

    lang = current_language()
    stats = GameMetricsAggregator().aggregate(
        student_name=ctx.student_name,
        period_description=describe_period(ctx.games, lang),
        games_data=report_input,
    )

    # Отчёт, собранный на другом языке, не показываем
    if st.session_state.get("cached_report_lang") != lang:
        st.session_state.pop("cached_coach_report", None)
        st.session_state.pop("cached_parent_report", None)

    # Одно главное действие. Файлы появляются рядом, когда отчёт уже собран.
    coach_report = st.session_state.get("cached_coach_report")
    with st.container(key="report_actions", horizontal=True):
        generate = st.button(t("reports.generate"), type="primary" if not coach_report else "secondary")
        if coach_report and st.session_state.get("cached_parent_report"):
            parent_report = st.session_state["cached_parent_report"]
            st.download_button(
                label=t("reports.download_parent"),
                data=st.session_state.get("cached_parent_pdf", b""),
                file_name=f"ChessMentor_Report_{parent_report.child_name.replace(' ', '_')}.pdf",
                mime="application/pdf",
                help=t("games.pdf_ru_note") if lang != "ru" else None,
            )
        if ctx.all_errors:
            st.download_button(
                label=t("reports.download_sheet"),
                data=worksheet_pdf(ctx),
                file_name=f"ChessWorksheet_{ctx.student_name.replace(' ', '_')}.pdf",
                mime="application/pdf",
                key="btn_download_worksheet_reports",
                help=t("games.pdf_ru_note") if lang != "ru" else None,
            )

    if generate:
        reporter = LLMReporterService(language=lang, gender=ctx.student.gender if ctx.student else None)
        with st.spinner(t("reports.spinner")):
            st.session_state["cached_coach_report"] = reporter.generate_coach_report(stats)
            st.session_state["cached_parent_report"] = reporter.generate_parent_report(stats)
            st.session_state["cached_report_lang"] = lang
            # PDF собирается один раз вместе с отчётом, а не при каждом обновлении страницы
            st.session_state["cached_parent_pdf"] = PDFReportGenerator.generate_parent_pdf(
                report=st.session_state["cached_parent_report"], stats=stats,
                coach_name=t("reports.coach_name", lang="ru"),
            )
        st.rerun()  # кнопки скачивания появляются в строке действий

    coach_report = st.session_state.get("cached_coach_report")
    parent_report = st.session_state.get("cached_parent_report")
    if not coach_report:
        return

    if role == ROLE_COACH:
        _coach_report(coach_report, stats)
    elif parent_report:
        _parent_report(parent_report, ctx)


def _recommendations(stats) -> List[Dict[str, Any]]:
    """Подборки задач Lichess с переведёнными названиями и причиной."""
    recs = []
    for rec in PuzzleGeneratorService.generate_recommendations(stats.top_tactical_weaknesses):
        title, description = theme_text(PuzzleGeneratorService.get_theme_info(rec["tag"])["theme"])
        if "count" in rec:
            reason = t("reports.freq", count=rec["count"], pct=rec["percentage"])
        else:
            reason = t("reports.freq_basic") if rec.get("reason") == "basic" else t("reports.freq_vision")
        recs.append({**rec, "title": title, "description": description, "reason_text": reason})
    return recs


def _coach_report(report, stats) -> None:
    render_html(f"""
    <section class="report">
        <h4 class="section-title">{t("reports.summary", name=rich_text(report.student_name))}</h4>
        <p class="lead">{rich_text(report.executive_summary)}</p>
    </section>
    """)

    patterns = "".join(
        f"""
        <li>
            <div class="pattern-head">
                <span class="pattern-title">{rich_text(p.title)}</span>
                <span class="pattern-freq {_SEVERITY_TONE.get(p.severity, 'warn')}">{rich_text(p.frequency)}</span>
            </div>
            <p>{rich_text(p.description)}</p>
        </li>"""
        for p in report.systemic_patterns
    )
    render_html(f"""
    <section class="report">
        <h4 class="section-title">{t("reports.patterns")}</h4>
        <ul class="pattern-list">{patterns}</ul>
        <h4 class="section-title">{t("reports.time")}</h4>
        <p>{rich_text(report.time_trouble_verdict)}</p>
        <h4 class="section-title">{t("reports.plan")}</h4>
        <ol class="lesson-plan">{"".join(f"<li>{rich_text(x)}</li>" for x in report.next_lessons_plan)}</ol>
    </section>
    """)

    recs = _recommendations(stats)
    homework = "".join(
        f"""
        <li>
            <div class="pattern-head">
                <span class="pattern-title">{rec['title']}</span>
                <span class="pattern-freq muted num">{t("reports.puzzles_n", n=rec['puzzles_recommended'])}</span>
            </div>
            <p>{rec['description']} <span class="muted">{rec['reason_text']}</span></p>
            <a class="text-link" href="{rec['url']}" target="_blank" rel="noopener">{t("reports.open_puzzles", title=rec['title'])} →</a>
        </li>"""
        for rec in recs
    )
    render_html(f"""
    <section class="report">
        <h4 class="section-title">{t("reports.homework")}</h4>
        <p class="section-caption">{t("reports.homework_caption")}</p>
        <ul class="pattern-list">{homework}</ul>
    </section>
    """)

    st.markdown(f"#### {t('reports.messenger')}")
    st.caption(t("reports.messenger_caption"))
    lines = [
        t("reports.msg_title", name=report.student_name), "", report.executive_summary, "",
        t("reports.msg_patterns"), *[f"- {p.title} ({p.frequency})" for p in report.systemic_patterns], "",
        t("reports.msg_homework"), *[f"- {r['title']}: {r['url']}" for r in recs], "",
        t("reports.msg_plan"), *[f"- {x}" for x in report.next_lessons_plan],
    ]
    st.code("\n".join(lines), language="text", wrap_lines=True)


def _parent_report(report, ctx: PageContext) -> None:
    render_html(f"""
    <section class="report">
        <h4 class="section-title">{t("reports.week", name=rich_text(report.child_name))}</h4>
        <p class="lead">{rich_text(report.greeting_and_summary)}</p>
    </section>
    """)

    skills = parent_skills(ctx.games, ctx.all_errors)
    render_html(skills_card(skills))

    render_html(f"""
    <section class="report">
        <h4 class="section-title">{t("reports.went_well")}</h4>
        <ul class="report-list plus">{"".join(f"<li>{rich_text(a)}</li>" for a in report.achievements)}</ul>
        <h4 class="section-title">{t("reports.next")}</h4>
        <ul class="report-list growth">{"".join(f"<li>{rich_text(g)}</li>" for g in report.areas_for_growth)}</ul>
        <h4 class="section-title">{t("reports.home")}</h4>
        <blockquote class="advice">{rich_text(report.home_support_advice)}</blockquote>
    </section>
    """)

    st.markdown(f"#### {t('reports.whatsapp')}")
    st.caption(t("reports.whatsapp_caption"))
    lines = [
        report.greeting_and_summary, "",
        f"{t('reports.went_well')}:", *[f"+ {a}" for a in report.achievements], "",
        f"{t('reports.next')}:", *[f"- {g}" for g in report.areas_for_growth], "",
        f"{t('reports.home')}:", report.home_support_advice, "",
        t("skills.msg_title"), *[f"- {skill_line(sk)}" for sk in skills],
    ]
    st.code("\n".join(lines), language="text", wrap_lines=True)
