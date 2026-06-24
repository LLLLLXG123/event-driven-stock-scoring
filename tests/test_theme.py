from securities.theme import COLORS, build_theme_css


def test_colors_has_core_tokens():
    for k in ("accent", "danger", "muted", "border", "text"):
        assert k in COLORS


def test_build_theme_css_substitutes_all_placeholders():
    css = build_theme_css()
    assert "$" not in css            # 占位符已全部替换，无残留
    assert COLORS["accent"] in css   # 主色注入成功
    assert "<style>" in css
