from securities.fonts import INTER_FONT_FACE_CSS


def test_has_three_font_faces():
    assert INTER_FONT_FACE_CSS.count("@font-face") == 3


def test_declares_inter_family():
    assert "font-family: 'Inter'" in INTER_FONT_FACE_CSS


def test_embeds_three_weights():
    for w in ("400", "500", "700"):
        assert f"font-weight: {w}" in INTER_FONT_FACE_CSS


def test_uses_base64_woff2_and_no_style_tag():
    assert "base64," in INTER_FONT_FACE_CSS
    assert "format('woff2')" in INTER_FONT_FACE_CSS
    assert "<style>" not in INTER_FONT_FACE_CSS


def test_base64_payload_non_trivial():
    # 三套子集 base64 后应有数万字符，远超占位
    assert len(INTER_FONT_FACE_CSS) > 50000
