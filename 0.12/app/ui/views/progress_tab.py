"""Вкладка «Прогресс»: итоги, точность по партиям, ошибки по стадиям и темам, дебюты."""
from typing import Dict

import streamlit as st

from app.services.opening_analyzer import OpeningAnalyzerService, OpeningGapInfo
from app.services.puzzle_service import PuzzleGeneratorService
from app.ui.charts import accuracy_timeline, bar_list
from app.ui.i18n import plural, t, theme_text
from app.ui.theme import PHASES, phase_name, render_svg_html
from app.services.insights import blind_spots, tilt_index
from app.ui.views.common import PageContext, esc, game_outcome, metrics_help, note_box, render_html, summarize
from app.ui.views.insights_view import blind_spot_map, tilt_card


def render(ctx: PageContext) -> None:
    if not ctx.games:
        render_html(note_box("info", t("progress.empty_title"), t("progress.empty_body")))
        return

    _summary(ctx)
    metrics_help()

    st.markdown(f"#### {t('progress.timeline')}")
    render_svg_html(accuracy_timeline(ctx.games, [game_outcome(g) for g in ctx.games]))

    col_phase, col_theme = st.columns(2, gap="large")
    with col_phase:
        _errors_by_phase(ctx)
    with col_theme:
        _errors_by_theme(ctx)

    st.markdown(f"#### {t('spots.title')}")
    st.caption(t("spots.caption"))
    render_html(blind_spot_map(blind_spots(ctx.all_errors)))

    st.markdown(f"#### {t('tilt.title')}")
    st.caption(t("tilt.caption"))
    render_html(tilt_card(tilt_index(ctx.games)))

    _repertoire(ctx)


def _summary(ctx: PageContext) -> None:
    """Четыре главные цифры строкой: крупно, моноширинным шрифтом, с короткой подписью под каждой."""
    summary = summarize(ctx.games)
    total, wins, draws, losses = summary.total, summary.wins, summary.draws, summary.losses
    avg_acc, avg_acpl = summary.avg_accuracy, summary.avg_acpl

    def kpi(label: str, value: str, unit: str = "", note: str = "", tone: str = "") -> str:
        unit_html = f"<small>{unit}</small>" if unit else ""
        return (f'<div class="kpi"><span class="kpi-lbl">{label}</span>'
                f'<span class="kpi-val num">{value}{unit_html}</span>'
                f'<span class="kpi-sub {tone}">{note}</span></div>')

    score = kpi(t("progress.score"), f"{summary.score_pct:g}", "%",
                t("progress.score_sub", w=wins, d=draws, l=losses, games=plural("games", total)))

    if avg_acc is None:
        accuracy = kpi(t("progress.avg_accuracy"), t("dash"), note=t("engine.unchecked", n=total))
    else:
        tone, key = (("good", "progress.acc_strong") if avg_acc >= 85 else
                     ("", "progress.acc_steady") if avg_acc >= 75 else ("warn", "progress.acc_practice"))
        accuracy = kpi(t("progress.avg_accuracy"), f"{avg_acc:g}", "%", t(key), tone)

    if avg_acpl is None:
        loss = kpi(t("progress.loss_per_move"), t("dash"))
    else:
        level = ("progress.level_master" if avg_acpl <= 25 else
                 "progress.level_cm" if avg_acpl <= 45 else "progress.level_club")
        loss = kpi(t("progress.loss_per_move"), str(avg_acpl), f" {t('unit.centipawns')}", t(level))

    tt_errors = sum(1 for e in ctx.all_errors if e.is_time_trouble)
    tt_note = t("progress.out_of", n=len(ctx.all_errors)) if ctx.all_errors else t("progress.no_errors")
    time_trouble = kpi(t("progress.time_trouble"), str(tt_errors), note=tt_note, tone="bad" if tt_errors else "good")

    render_html(f'<div class="kpis">{score}{accuracy}{loss}{time_trouble}</div>')


def _errors_by_phase(ctx: PageContext) -> None:
    st.markdown(f"#### {t('progress.by_phase')}")
    counts = {phase: 0 for phase in PHASES}
    for e in ctx.all_errors:
        if e.phase in counts:
            counts[e.phase] += 1
    render_html(bar_list([(phase_name(p), n) for p, n in counts.items()]))


def _errors_by_theme(ctx: PageContext) -> None:
    st.markdown(f"#### {t('progress.by_theme')}")
    counts: Dict[str, int] = {}
    for e in ctx.all_errors:
        title, _ = theme_text(PuzzleGeneratorService.get_theme_info(e.tactical_tag or "tactical_blunder")["theme"])
        counts[title] = counts.get(title, 0) + 1
    if not counts:
        render_html(f'<div class="bars"><span class="bars-empty">{t("progress.no_tactics")}</span></div>')
        return
    # Самая частая тема — сверху и красным
    ordered = sorted(counts.items(), key=lambda item: item[1], reverse=True)
    render_html(bar_list(ordered, highlight_top=True))


# ---------------------------------------------------------------------------
# Дебютный репертуар
# ---------------------------------------------------------------------------
# Статус дебюта: класс строки и подпись. Цвет — только у «слабого места» и «стоит разобрать»
_STATUS_STYLE = {
    "red": ("status-hole", "rep.status_red", "rep.tip_red"),
    "amber": ("status-review", "rep.status_amber", "rep.tip_amber"),
    "green": ("status-ok", "rep.status_green", "rep.tip_green"),
}


def _color_word(color: str) -> str:
    return t("color.white_inst") if color == "white" else t("color.black_inst")


def _repertoire(ctx: PageContext) -> None:
    st.markdown(f"#### {t('rep.title')}")
    st.caption(t("rep.caption"))
    result = OpeningAnalyzerService.analyze_repertoire(games=ctx.games, student_name=ctx.student_name)

    if result.repertoire_holes:
        top = result.repertoire_holes[0]
        body = t("rep.holes_body", name=esc(top.name), color=_color_word(top.color), wins=f"{top.win_rate:g}",
                 games=plural("games", top.games_count), acpl=top.opening_acpl if top.opening_acpl is not None else t("dash"))
        render_html(note_box("bad", t("rep.holes_title", n=len(result.repertoire_holes)), body))
    else:
        render_html(note_box("good", t("rep.ok_title"), t("rep.ok_body")))


    choices = {
        "white": (t("rep.as_white", n=len(result.white_openings)), result.white_openings),
        "black": (t("rep.as_black", n=len(result.black_openings)), result.black_openings),
        "weak": (t("rep.only_weak", n=len(result.repertoire_holes)), result.repertoire_holes),
    }
    default = "white" if result.white_openings else ("black" if result.black_openings else "weak")
    choice = st.radio(
        t("rep.show"),
        options=list(choices),
        index=list(choices).index(default),
        format_func=lambda key: choices[key][0],
        horizontal=True,
        label_visibility="collapsed",
    )
    openings = choices[choice][1]
    if not openings:
        st.caption(t("rep.none"))
        return
    for opening in openings:
        _opening_card(opening)


def _opening_card(op: OpeningGapInfo) -> None:
    """Строка дебюта: название и статус, под ними четыре цифры и совет тренеру."""
    row_cls, status_key, tip_key = _STATUS_STYLE.get(op.status_color, _STATUS_STYLE["green"])
    accuracy = f"{op.opening_accuracy:g}%" if op.opening_accuracy is not None else t("dash")
    loss = t("rep.loss", n=op.opening_acpl) if op.opening_acpl is not None else ""
    wins_cls = "good" if op.win_rate >= 50 else ("warn" if op.win_rate >= 40 else "bad")
    early_cls = "bad" if op.early_blunders_count else ("warn" if op.early_errors_count else "")

    render_html(f"""
    <article class="opening {row_cls}">
        <div class="opening-head">
            <span class="eco num">{esc(op.eco)}</span>
            <span class="opening-name">{esc(op.name)}</span>
            <span class="opening-color">{t("rep.plays_as", color=_color_word(op.color))}</span>
            <span class="opening-status">{t(status_key)}</span>
        </div>
        <dl class="opening-stats">
            <div><dt>{t("rep.games")}</dt><dd class="num">{op.games_count}
                <span class="wdl">+{op.wins} ={op.draws} −{op.losses}</span></dd></div>
            <div><dt>{t("rep.wins")}</dt><dd class="num {wins_cls}">{op.win_rate:g}%</dd></div>
            <div><dt>{t("rep.accuracy")}</dt><dd class="num">{accuracy} <span class="wdl">{loss}</span></dd></div>
            <div><dt>{t("rep.early")}</dt><dd class="num {early_cls}">{op.early_errors_count}
                <span class="wdl">{t("rep.early_blunders", n=op.early_blunders_count)}</span></dd></div>
        </dl>
        <p class="opening-tip"><b>{t("rep.tip_label")}</b> {t(tip_key)}</p>
    </article>
    """)
