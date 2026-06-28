from securities.scroll import build_scroll_into_view_html


def test_contains_selector():
    html = build_scroll_into_view_html(".st-key-ev_42")
    assert ".st-key-ev_42" in html


def test_uses_parent_document_and_query_selector():
    html = build_scroll_into_view_html(".st-key-ev_1")
    assert "window.parent.document.querySelector" in html
    assert "scrollIntoView" in html


def test_smooth_behavior_and_guarded():
    html = build_scroll_into_view_html(".st-key-ev_1")
    assert "smooth" in html
    assert "if (el)" in html          # 取不到元素时不报错


def test_scroll_is_deferred_until_layout_settles():
    # 延后一拍再滚，等父页面 rerun 布局/滚动锚定 settle，避免落到详情中部
    html = build_scroll_into_view_html(".st-key-ev_1")
    assert "setTimeout" in html


def test_is_html_document_with_script():
    html = build_scroll_into_view_html(".st-key-ev_7")
    assert "<script>" in html and "</script>" in html


def test_distinct_selectors_produce_distinct_html():
    assert build_scroll_into_view_html(".st-key-ev_1") != \
           build_scroll_into_view_html(".st-key-ev_2")
