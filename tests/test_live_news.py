from securities.models import NewsEvent
from securities.live_news import latest_news, build_news_html


def ev(title, publish, source="东方财富", url="http://x"):
    return NewsEvent(title=title, content="", source=source, url=url,
                     publish_time=publish, fetched_at="t")


def test_latest_news_sorts_desc_and_truncates():
    events = [
        ev("旧", "2026-06-25 09:00:00"),
        ev("新", "2026-06-27 15:00:00"),
        ev("中", "2026-06-26 10:00:00"),
    ]
    out = latest_news(events, n=2)
    assert [x["title"] for x in out] == ["新", "中"]


def test_latest_news_unparsable_time_sinks_to_bottom():
    events = [ev("坏", "坏数据"), ev("好", "2026-06-27 09:00:00")]
    out = latest_news(events, n=5)
    assert out[0]["title"] == "好"
    assert out[-1]["title"] == "坏"


def test_latest_news_merged_source_takes_first():
    events = [ev("x", "2026-06-27 09:00:00", source="财联社/东方财富")]
    assert latest_news(events, 1)[0]["source"] == "财联社"


def test_build_news_html_contains_title_url_source():
    items = [{"title": "央行降准", "source": "新浪财经",
              "url": "http://a/1", "time": "2026-06-27 09:00"}]
    out = build_news_html(items)
    assert "http://a/1" in out
    assert "新浪财经" in out
    assert 'target="_blank"' in out
    assert "央行降准" in out        # 标题完整文本（已去掉逐字波浪，避免中文字重叠）


def test_build_news_html_escapes_special_chars():
    items = [{"title": "A<b>x", "source": "东方财富",
              "url": "http://a?q=1&z=2", "time": "t"}]
    out = build_news_html(items)
    assert "<b>" not in out         # 标题里的 <b> 必须被转义，不能裸露破坏 HTML
    assert "&lt;" in out


def test_build_news_html_empty_shows_placeholder():
    assert "暂无法获取" in build_news_html([])
