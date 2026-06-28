from securities.scroll import build_scroll_into_view_html


def test_contains_anchor_id():
    html = build_scroll_into_view_html("ev-anchor-42")
    assert "ev-anchor-42" in html


def test_uses_parent_document_and_scroll_into_view():
    html = build_scroll_into_view_html("ev-anchor-1")
    assert "window.parent.document.getElementById" in html
    assert "scrollIntoView" in html


def test_smooth_behavior_and_guarded():
    html = build_scroll_into_view_html("ev-anchor-1")
    assert "smooth" in html
    assert "if (el)" in html          # 取不到锚点时不报错


def test_is_html_document_with_script():
    html = build_scroll_into_view_html("ev-anchor-7")
    assert "<script>" in html and "</script>" in html


def test_distinct_ids_produce_distinct_html():
    assert build_scroll_into_view_html("ev-anchor-1") != \
           build_scroll_into_view_html("ev-anchor-2")
