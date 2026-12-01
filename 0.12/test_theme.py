"""Тесты файлов темы.

CSS попадает на страницу через st.html, а его санитайзер выбрасывает весь блок
<style>, если внутри встречается что-то похожее на тег (например, «<span>» в
комментарии). Тогда приложение остаётся без оформления без всякой ошибки.
"""
from pathlib import Path

STYLES = Path(__file__).parent / "app" / "ui" / "styles"


def test_css_has_no_tag_like_text():
    for css in STYLES.glob("*.css"):
        assert "<" not in css.read_text(encoding="utf-8"), f"{css.name}: '<' makes st.html drop the whole stylesheet"


def test_evening_theme_redefines_every_colour_token():
    day = (STYLES / "theme.css").read_text(encoding="utf-8")
    evening = (STYLES / "evening.css").read_text(encoding="utf-8")
    colour_tokens = ["--canvas", "--surface", "--sunken", "--ink", "--ink-2", "--ink-3", "--line", "--line-2",
                     "--accent", "--accent-soft", "--on-accent", "--bad", "--bad-soft", "--warn"]
    for token in colour_tokens:
        assert f"{token}:" in day and f"{token}:" in evening, token
