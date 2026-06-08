from securities.crawler import normalize_news
from securities.models import NewsEvent


def test_normalize_maps_chinese_columns():
    raw = [
        {"标题": "央行降准", "摘要": "释放流动性",
         "发布时间": "2026-06-08 09:00:00", "链接": "http://a"},
        {"标题": "发改委发文", "摘要": "支持新能源",
         "发布时间": "2026-06-08 09:30:00", "链接": "http://b"},
    ]
    events = normalize_news(raw, source="东方财富", now="2026-06-08T10:00:00")
    assert all(isinstance(e, NewsEvent) for e in events)
    assert events[0].title == "央行降准"
    assert events[0].content == "释放流动性"
    assert events[0].source == "东方财富"
    assert events[0].url == "http://a"
    assert events[0].fetched_at == "2026-06-08T10:00:00"


def test_normalize_skips_rows_without_title():
    raw = [{"标题": "", "摘要": "x", "发布时间": "t", "链接": "u"}]
    assert normalize_news(raw, source="东方财富", now="t2") == []
