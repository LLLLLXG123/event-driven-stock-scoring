from securities.theme import COLORS, build_theme_css


def test_colors_has_core_tokens():
    for k in ("accent", "danger", "muted", "border", "text"):
        assert k in COLORS


def test_build_theme_css_substitutes_all_placeholders():
    css = build_theme_css()
    assert "$" not in css            # 占位符已全部替换，无残留
    assert COLORS["accent"] in css   # 主色注入成功
    assert "<style>" in css


def test_theme_injects_inter_font_face():
    css = build_theme_css()
    assert "@font-face" in css
    assert "font-family: 'Inter'" in css


def test_theme_sets_font_family_stack_and_tnum():
    css = build_theme_css()
    assert '"Inter"' in css                        # 字体栈里有 Inter
    assert "Microsoft YaHei" in css                # 中文系统回退
    assert 'font-feature-settings: "tnum"' in css  # 等宽数字


def test_theme_single_style_tag_and_no_placeholder():
    css = build_theme_css()
    assert css.count("<style>") == 1               # 仍是单一 style 块
    assert "$" not in css                          # 占位符全替换、base64 无 $


def test_theme_has_scroll_anchor_margin():
    css = build_theme_css()
    assert "scroll-margin-top" in css
    assert "st-key-ev_" in css


def test_theme_disables_overflow_anchor():
    css = build_theme_css()
    assert "overflow-anchor: none" in css


def test_theme_has_responsive_stacking():
    css = build_theme_css()
    assert "@media" in css
    assert "max-width: 1000px" in css
    assert "flex-direction: column" in css
