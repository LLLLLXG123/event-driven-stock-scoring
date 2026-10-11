import logging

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


from securities import crawler
from securities.crawler import _fill_title_from_content, _merge_date_time_cols


def test_merge_date_time_cols_for_cls():
    raw = [{"标题": "x", "发布日期": "2026-06-12", "发布时间": "09:30:00"}]
    _merge_date_time_cols(raw)
    assert raw[0]["发布时间"] == "2026-06-12 09:30:00"


def test_fill_title_from_content_for_sina():
    raw = [{"内容": "央行今日开展逆回购操作", "时间": "t"},
           {"标题": "已有标题", "内容": "正文", "时间": "t"}]
    _fill_title_from_content(raw)
    assert raw[0]["标题"] == "央行今日开展逆回购操作"
    assert raw[1]["标题"] == "已有标题"


def test_fetch_all_tolerates_single_source_failure(monkeypatch, caplog):
    def ok():
        return [NewsEvent(title="A", content="", source="s1", url="u",
                          publish_time="t", fetched_at="t2")]
    def boom():
        raise RuntimeError("接口挂了")
    monkeypatch.setattr(crawler, "_FETCHERS", [ok, boom])
    with caplog.at_level(logging.WARNING):
        events = crawler.fetch_all()
    assert len(events) == 1 and events[0].title == "A"
    # 告警走 logging（可分级、可定向），不再是裸 print
    assert "boom" in caplog.text and "接口挂了" in caplog.text
    assert any(r.levelname == "WARNING" for r in caplog.records)


def test_fetch_all_respects_enabled_subset(monkeypatch):
    def a():
        return [NewsEvent(title="A", content="", source="甲", url="u",
                          publish_time="t", fetched_at="t2")]
    def b():
        return [NewsEvent(title="B", content="", source="乙", url="u",
                          publish_time="t", fetched_at="t2")]
    monkeypatch.setattr(crawler, "_FETCHER_REGISTRY", {"甲": a, "乙": b})
    events = crawler.fetch_all(enabled={"甲"})
    assert [e.title for e in events] == ["A"]   # 只抓被启用的源


def test_fetch_all_enabled_none_抓全部(monkeypatch):
    calls = []
    monkeypatch.setattr(crawler, "_FETCHERS",
                        [lambda: (calls.append(1), [])[1],
                         lambda: (calls.append(1), [])[1]])
    crawler.fetch_all()                          # enabled=None 时走 _FETCHERS
    assert len(calls) == 2


def test_em_items_to_events_keeps_stock_list():
    """东财快讯直连：字段映射与 akshare 一致，并保留 stockList。"""
    items = [
        {"title": "茅台发布公告", "summary": "摘要", "showTime": "2026-07-08 09:00:00",
         "code": "202607081234", "stockList": ["1.600519"]},
        {"title": "", "summary": "无标题丢弃", "showTime": "t", "code": "x", "stockList": []},
        {"title": "无关联股票", "summary": "s", "showTime": "2026-07-08 10:00:00",
         "code": "202607085678", "stockList": []},
    ]
    events = crawler.em_items_to_events(items, now="2026-10-11T10:00:00")
    assert len(events) == 2
    e = events[0]
    assert (e.title, e.content, e.source, e.publish_time, e.fetched_at) == (
        "茅台发布公告", "摘要", "东方财富", "2026-07-08 09:00:00", "2026-10-11T10:00:00")
    assert e.url == "https://finance.eastmoney.com/a/202607081234.html"
    assert e.related_codes == ["1.600519"]
    assert events[1].related_codes is None   # 空列表归一为 None


def test_em_cursor_for_time():
    """东财游标 ≈ Unix 秒 × 10^6（北京时间），可直接跳到任意时刻。"""
    assert crawler.em_cursor_for("2026-07-08 09:00:00") == 1783472400 * 10**6


def test_em_collect_since_pages_until_reaching_since():
    """按游标往回翻，直到本页最早一条不晚于 since；只返回晚于 since 的条目。"""
    pages = {
        "": ([{"showTime": "2026-10-12 10:00:00", "code": "a"},
              {"showTime": "2026-10-12 09:00:00", "code": "b"}], "c1"),
        "c1": ([{"showTime": "2026-10-11 23:00:00", "code": "c"},
                {"showTime": "2026-10-11 08:00:00", "code": "d"}], "c2"),
    }
    calls = []

    def fake_page(cursor):
        calls.append(cursor)
        return pages[cursor]

    items = crawler.em_collect_since("2026-10-11 20:00:00", fake_page, pace=0)
    assert [x["code"] for x in items] == ["a", "b", "c"]
    assert calls == ["", "c1"]          # 第二页已越过 since，不再翻第三页


def test_em_collect_since_stops_on_empty_page():
    items = crawler.em_collect_since("2026-01-01 00:00:00", lambda c: ([], None), pace=0)
    assert items == []
