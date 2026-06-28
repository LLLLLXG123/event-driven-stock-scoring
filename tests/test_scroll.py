from securities.scroll import build_scroll_into_view_html, NOOP_HTML


def test_contains_selector():
    html = build_scroll_into_view_html(".st-key-ev_42")
    assert ".st-key-ev_42" in html


def test_uses_parent_document_and_query_selector():
    html = build_scroll_into_view_html(".st-key-ev_1")
    assert "window.parent.document.querySelector" in html
    assert "scrollIntoView" in html


def test_smooth_scroll_to_start_and_guarded():
    html = build_scroll_into_view_html(".st-key-ev_1")
    assert "block: 'start'" in html
    assert "if (el)" in html            # 取不到元素时不报错
    assert "smooth" in html             # 平滑滑动（滚动锚定已关，单段不抖）


def test_deferred_one_frame_via_raf():
    # 单帧 requestAnimationFrame：等父页面 rerun 布局 settle 后一次到位
    html = build_scroll_into_view_html(".st-key-ev_1")
    assert "requestAnimationFrame" in html


def test_is_html_document_with_script():
    html = build_scroll_into_view_html(".st-key-ev_7")
    assert "<script>" in html and "</script>" in html


def test_distinct_selectors_produce_distinct_html():
    assert build_scroll_into_view_html(".st-key-ev_1") != \
           build_scroll_into_view_html(".st-key-ev_2")


def test_noop_html_does_not_scroll():
    # 常驻末尾 iframe 在无滚动目标时吃这份空文档：不含脚本、不滚动
    assert "scrollIntoView" not in NOOP_HTML
    assert "<script>" not in NOOP_HTML
