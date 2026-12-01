"""HTML для новых аналитических блоков: карта слепых зон, индекс тильта, навыки для родителей.

Расчёты — в app/services/insights.py; здесь только разметка и переводы.
"""
from typing import List

from app.services.insights import FLANKS, PHASES, BlindSpots, Skill, TiltReport
from app.ui.charts import bar_list
from app.ui.i18n import t, theme_text
from app.ui.theme import phase_name

# Цвет подписи уровня: акцент только у сильной стороны, предупреждение — у растущей
_LEVEL_TONE = {"strong": "good", "steady": "", "growing": "warn", None: "muted"}


# ---------------------------------------------------------------------------
# Карта слепых зон
# ---------------------------------------------------------------------------
def blind_spot_map(spots: BlindSpots) -> str:
    """Тепловая карта «тема × стадия» + фланги доски + цейтнот."""
    if not spots.total:
        return f'<div class="bars"><span class="bars-empty">{t("spots.empty")}</span></div>'

    peak = max(n for row in spots.grid.values() for n in row.values()) or 1
    head = "".join(f"<th>{phase_name(p)}</th>" for p in PHASES)
    rows = []
    for slug in spots.themes:
        title, _ = theme_text(slug)
        cells = []
        for phase in PHASES:
            n = spots.grid[slug][phase]
            # Насыщенность клетки — доля от самой «горячей» клетки (12–80 % красного поверх фона)
            strength = 0 if not n else round(12 + 68 * n / peak)
            is_top = spots.top is not None and (slug, phase) == spots.top[:2]
            cells.append(
                f'<td class="num {"hot" if is_top else ""}" style="--heat:{strength}%">{n if n else ""}</td>'
            )
        rows.append(f'<tr><th scope="row">{title}</th>{"".join(cells)}<td class="sum num">{sum(spots.grid[slug].values())}</td></tr>')

    top_line = ""
    if spots.top:
        slug, phase, n = spots.top
        top_line = f'<p class="spots-top">{t("spots.top", theme=theme_text(slug)[0], phase=phase_name(phase).lower(), n=n)}</p>'

    flanks = bar_list([(t(f"spots.{f}"), spots.flanks[f]) for f in FLANKS])
    return f"""
    <div class="spots">
        {top_line}
        <div class="heat-wrap"><table class="heat">
            <thead><tr><th>{t("spots.theme_col")}</th>{head}<th class="sum">{t("spots.total")}</th></tr></thead>
            <tbody>{"".join(rows)}</tbody>
        </table></div>
        <div class="spots-side">
            <div class="lbl">{t("spots.flanks")}</div>
            {flanks}
            <div class="lbl spots-time">{t("spots.time", n=spots.time_trouble, total=spots.total)}</div>
        </div>
    </div>
    """


# ---------------------------------------------------------------------------
# Индекс тильта
# ---------------------------------------------------------------------------
def tilt_card(report: TiltReport) -> str:
    """Две цифры рядом (после поражения / в остальных партиях) и вывод одной фразой."""
    streak = f'<p class="tilt-streak">{t("tilt.streak", n=report.longest_blunder_streak)}</p>'
    if report.status != "ok":
        body = t("tilt.not_enough", a=report.after_loss_games, b=report.baseline_games)
        return f'<div class="tilt"><p class="tilt-verdict muted">{body}</p>{streak}</div>'

    tone = {"low": "good", "moderate": "warn", "high": "bad"}[report.level]
    verdict = t(f"tilt.level_{report.level}", drop=f"{report.drop:g}")

    def column(label: str, value: float, games: int, cls: str) -> str:
        return f"""
        <div class="tilt-col">
            <span class="kpi-lbl">{label}</span>
            <span class="kpi-val num">{value:g}<small>%</small></span>
            <div class="meter {cls}"><i style="width:{min(100.0, value)}%"></i></div>
            <span class="kpi-sub">{t("tilt.games_n", n=games)}</span>
        </div>"""

    return f"""
    <div class="tilt">
        <div class="tilt-cols">
            {column(t("tilt.after_loss"), report.after_loss_accuracy, report.after_loss_games, "meter-bad")}
            {column(t("tilt.baseline"), report.baseline_accuracy, report.baseline_games, "")}
        </div>
        <p class="tilt-verdict {tone}">{verdict}</p>
        {streak}
    </div>
    """


# ---------------------------------------------------------------------------
# Навыки для родителей
# ---------------------------------------------------------------------------
def _level_label(skill: Skill) -> str:
    return t(f"skills.level_{skill.level}") if skill.level else t("skills.level_none")


def skills_card(skills: List[Skill]) -> str:
    """Четыре навыка строками: название, уровень словом и что за ним стоит."""
    rows = []
    for sk in skills:
        text = t(f"skills.{sk.key}_text", value=f"{sk.value:g}") if sk.level else t("skills.no_data_text")
        rows.append(f"""
        <li class="skill">
            <span class="skill-name">{t(f"skills.{sk.key}")}</span>
            <span class="skill-level {_LEVEL_TONE[sk.level]}">{_level_label(sk)}</span>
            <p>{text}</p>
        </li>""")
    return f"""
    <section class="skills">
        <h4 class="section-title">{t("skills.title")}</h4>
        <p class="section-caption">{t("skills.caption")}</p>
        <ul class="skill-list">{"".join(rows)}</ul>
    </section>
    """


def skill_line(skill: Skill) -> str:
    """Одна строка навыка для сообщения в WhatsApp."""
    return f"{t(f'skills.{skill.key}')}: {_level_label(skill).lower()}"
