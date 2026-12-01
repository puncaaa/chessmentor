"""Визуальная тема дашборда: подключение CSS, расцветки доски и небольшие HTML-хелперы.

Вся стилизация живёт в ``styles/theme.css`` (токены — CSS-переменные в :root),
вечерняя тема — в ``styles/evening.css`` (те же токены, переопределённые).
Здесь: выбор темы и расцветки доски, подключение CSS, разметка повторяющихся элементов.
"""
import html
import re
from functools import lru_cache
from pathlib import Path
from typing import Optional

import streamlit as st

from app.ui.i18n import t

_STYLES = Path(__file__).parent / "styles"

# Тема страницы: дневной турнирный зал или вечерний (тёмный) режим
THEMES = ("day", "evening")
DEFAULT_THEME = "day"

# Расцветки доски: светлое поле, тёмное поле, рамка
BOARD_PALETTES = {
    "tournament": {"light": "#E8EBCB", "dark": "#7C9A5E", "frame": "#364F27"},
    "wood": {"light": "#EED9B6", "dark": "#B58863", "frame": "#6B4A2E"},
    "marble": {"light": "#E4E7EA", "dark": "#8E9DAB", "frame": "#4A5663"},
}
DEFAULT_BOARD = "tournament"

# Цвета интерфейса доски. iframe не видит CSS страницы, поэтому те же токены,
# что в styles/theme.css и styles/evening.css, передаются явно.
_BOARD_UI = {
    "day": {"canvas": "#F7F6F2", "ink": "#17191B", "ink2": "#55595E", "line": "#E4E2DB",
            "accent": "#1F6A47", "accentSoft": "#E4EFE8", "bad": "#B42318", "badSoft": "#FBE9E6"},
    "evening": {"canvas": "#131614", "ink": "#ECEEEA", "ink2": "#AEB3AD", "line": "#2A2F2B",
                "accent": "#7FC79E", "accentSoft": "#1E2E25", "bad": "#F2857A", "badSoft": "#3A2220"},
}

# Шахматные знаки аннотации вместо слов BLUNDER / MISTAKE / INACCURACY.
SEVERITY_GLYPHS = {"blunder": "??", "mistake": "?", "inaccuracy": "?!"}
PHASES = ("opening", "middlegame", "endgame")

# Эмодзи, которые сервисы вставляют в текст отчётов (⚠️, 🔍 и т.п.).
_EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u26FF\u2700-\u27BF\uFE0F]")

_FIGURINES = {"K": "♔", "Q": "♕", "R": "♖", "B": "♗", "N": "♘"}


@lru_cache(maxsize=None)
def _css(theme: str) -> str:
    """CSS темы читается с диска один раз за запуск, а не при каждом обновлении страницы."""
    css = (_STYLES / "theme.css").read_text(encoding="utf-8")
    if theme == "evening":
        css += "\n" + (_STYLES / "evening.css").read_text(encoding="utf-8")
    return f"<style>{css}</style>"


def current_theme() -> str:
    theme = st.session_state.get("theme", DEFAULT_THEME)
    return theme if theme in THEMES else DEFAULT_THEME


def current_board() -> str:
    board = st.session_state.get("board_palette", DEFAULT_BOARD)
    return board if board in BOARD_PALETTES else DEFAULT_BOARD


def init_appearance() -> None:
    """Тема и доска из адреса страницы (?theme=evening&board=wood), чтобы пережить перезагрузку."""
    if "theme" not in st.session_state:
        st.session_state["theme"] = st.query_params.get("theme", DEFAULT_THEME)
    if "board_palette" not in st.session_state:
        st.session_state["board_palette"] = st.query_params.get("board", DEFAULT_BOARD)


def inject_theme() -> None:
    """Подключает CSS выбранной темы."""
    st.html(_css(current_theme()))


def board_colors() -> dict:
    """Цвета для компонента доски: клетки выбранной расцветки + цвета интерфейса темы."""
    palette = BOARD_PALETTES[current_board()]
    return {"sqLight": palette["light"], "sqDark": palette["dark"], "frame": palette["frame"], **_BOARD_UI[current_theme()]}


def appearance_controls() -> None:
    """Переключатель темы и выбор доски для боковой панели."""
    with st.container(key="seg_theme"):
        theme = st.radio(
            t("appearance.theme"),
            options=list(THEMES),
            index=list(THEMES).index(current_theme()),
            format_func=lambda x: t(f"appearance.{x}"),
            horizontal=True,
            label_visibility="collapsed",
        )
    board = st.selectbox(
        t("appearance.board"),
        options=list(BOARD_PALETTES),
        index=list(BOARD_PALETTES).index(current_board()),
        format_func=lambda x: t(f"appearance.board_{x}"),
    )
    if theme != st.session_state.get("theme") or board != st.session_state.get("board_palette"):
        st.session_state["theme"], st.session_state["board_palette"] = theme, board
        st.query_params["theme"], st.query_params["board"] = theme, board
        st.rerun()


def render_svg_html(markup: str) -> None:
    """Рендерит HTML с встроенным SVG.

    ``st.html`` вырезает теги ``<svg>``, а ``st.markdown`` их сохраняет. Чтобы
    Markdown не принял отступы за блок кода, разметка сжимается в одну строку.
    """
    compact = " ".join(line.strip() for line in markup.splitlines() if line.strip())
    st.markdown(compact, unsafe_allow_html=True)


def figurine(san: Optional[str]) -> str:
    """Переводит SAN в фигурную нотацию: ``Nf3`` → ``♘f3`` (как в шахматных книгах)."""
    if not san:
        return ""
    return "".join(_FIGURINES.get(ch, ch) for ch in san)


def severity_glyph(severity: Optional[str]) -> str:
    return SEVERITY_GLYPHS.get(severity or "", "?")


def severity_label(severity: Optional[str]) -> str:
    """«Зевок» / «Blunder» и т.д. на текущем языке."""
    return t(f"severity.{severity}") if severity in SEVERITY_GLYPHS else (severity or "")


def severity_mark(severity: str, count: Optional[int] = None, with_label: bool = True) -> str:
    """HTML-метка ошибки: ``??``, ``?`` или ``?!`` с подписью и, если передано, количеством."""
    glyph, label = severity_glyph(severity), severity_label(severity)
    if with_label:
        caption = f"<span>{label if count is None else f'{label}: {count}'}</span>"
    else:
        # Компактный вид: только знак и число, подпись — во всплывающей подсказке
        caption = f"<span>{count}</span>" if count is not None else ""
        return f'<span class="mark mark-{severity}" title="{label}"><b>{glyph}</b>{caption}</span>'

    return f'<span class="mark mark-{severity}"><b>{glyph}</b>{caption}</span>'


def rich_text(text: Optional[str]) -> str:
    """Экранирует текст для HTML и превращает ``**жирный**`` из отчётов в ``<b>``."""
    safe = html.escape(_EMOJI.sub("", text or "").strip())
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", safe).replace("\n", "<br>")


def phase_name(phase: Optional[str]) -> str:
    """«Дебют» / «Opening» и т.д. на текущем языке."""
    return t(f"phase.{phase}") if phase in PHASES else (phase or t("dash"))
