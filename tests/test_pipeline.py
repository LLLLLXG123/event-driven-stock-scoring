import json
from securities.models import NewsEvent, Analysis
from securities.storage import Storage
from securities.pipeline import run_pipeline, refresh_data, fetch_and_ingest


CONFIG = {"top_n": 1}

KB = {
    "dimensions": {
        "entity_level": {"label": "主体层级", "weight": 0.30, "tiers": [
            {"name": "国家核心", "score": 3.0, "words": ["国务院", "央行"]},
        ]},
        "action_strength": {"label": "动作强度", "weight": 0.30, "tiers": [
            {"name": "正式生效", "score": 3.0, "words": ["降准"]},
        ]},
        "event_type": {"label": "事件类型", "weight": 0.25, "tiers": [
            {"name": "货币政策", "score": 3.0, "words": ["降准"]},
            {"name": "业绩经营", "score": 1.0, "words": ["涨停"]},
        ]},
        "impact_scope": {"label": "影响范围", "weight": 0.15, "tiers": [
            {"name": "全市场宏观", "score": 2.0, "words": ["A股"]},
        ]},
    },
}


def ev(title):
    return NewsEvent(title=title, content="", source="东方财富", url="u_" + title,
                     publish_time="t", fetched_at="t2")


class FakeLLM:
    def __init__(self):
        self.calls = 0

    def chat(self, messages, temperature=0.3):
        self.calls += 1
        return json.dumps({
            "event_type": "测试", "industry_chain": "A→B",
            "beneficiaries": [], "losers": [],
            "short_term_score": 1, "long_term_score": 1, "confidence": 0.5,
        }, ensure_ascii=False)


def test_pipeline_scores_stores_and_analyzes_top_n(tmp_path):
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    llm = FakeLLM()
    raw_events = [ev("降准利好"), ev("涨停潮"), ev("天气晴")]

    run_pipeline(raw_events, db, llm, CONFIG, KB)

    assert len(db.get_events()) == 3
    assert llm.calls == 1
    top = db.get_events()[0]
    assert top.title == "降准利好"
    assert top.id is not None
    assert db.get_analysis_for_event(top.id) is not None
    others = [e for e in db.get_events() if e.title != "降准利好"]
    assert all(e.id is not None and db.get_analysis_for_event(e.id) is None for e in others)


def test_pipeline_skips_already_analyzed(tmp_path):
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    llm = FakeLLM()
    raw_events = [ev("降准利好")]

    run_pipeline(raw_events, db, llm, CONFIG, KB)
    run_pipeline(raw_events, db, llm, CONFIG, KB)

    assert llm.calls == 1


from datetime import datetime


def test_pipeline_dedups_cross_source(tmp_path):
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    llm = FakeLLM()
    now = datetime.now().isoformat(timespec="seconds")
    first = NewsEvent(title="央行宣布全面降准0.5个百分点", content="", source="东方财富",
                      url="u1", publish_time="2026-06-12 09:00:00", fetched_at=now)
    run_pipeline([first], db, llm, CONFIG, KB)

    rewrite = NewsEvent(title="央行宣布全面降准 0.5 个百分点！", content="", source="财联社",
                        url="u2", publish_time="2026-06-12 09:01:00", fetched_at=now)
    run_pipeline([rewrite], db, llm, CONFIG, KB)

    events = db.get_events()
    assert len(events) == 1                          # 改写稿被判重丢弃
    assert events[0].source == "东方财富/财联社"     # 源名合并回库内条目


def test_refresh_data_runs_pipeline_and_returns_count(tmp_path):
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    llm = FakeLLM()
    fake_events = [ev("降准利好"), ev("发改委发文")]
    n = refresh_data(db, llm, CONFIG, KB, fetch=lambda: fake_events)
    assert n == 2                       # 返回抓取条数
    assert len(db.get_events()) == 2    # 已入库
    assert llm.calls == 1               # top_n=1，只解析榜首


def test_fetch_and_ingest_stores_without_analyzing(tmp_path):
    # app 刷新入口：只抓取+去重+入库，不预解析（解析改按需，点开才触发）
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    fake_events = [ev("降准利好"), ev("发改委发文")]
    n = fetch_and_ingest(db, CONFIG, KB, fetch=lambda: fake_events)
    assert n == 2                       # 返回抓取条数
    assert len(db.get_events()) == 2    # 已入库
    # 关键：没有任何事件被解析
    assert all(e.id is not None and db.get_analysis_for_event(e.id) is None
               for e in db.get_events())


from securities.pipeline import _enabled_sources


def test_enabled_sources_filters_disabled():
    cfg = {"sources": {"东方财富": True, "财联社": False, "同花顺": True}}
    assert _enabled_sources(cfg) == {"东方财富", "同花顺"}


def test_enabled_sources_none_when_absent_or_all_on():
    assert _enabled_sources({}) is None
    assert _enabled_sources({"sources": {"东方财富": True, "财联社": True}}) is None


from securities.pipeline import load_config_kb


def test_config_thresholds_loaded():
    # 业务可调阈值集中在 config，代码各处读它（单一真相来源）
    config, _ = load_config_kb()
    th = config["thresholds"]
    assert th["sim_threshold"] == 0.75
    assert th["dedup_window_days"] == 3
    assert th["direction_strong"] == 2


from securities.pipeline import ingest_events_by_day


def _ev_at(title, pt, source="东方财富"):
    return NewsEvent(title=title, content="", source=source, url="u-" + title,
                     publish_time=pt, fetched_at="2026-10-11T10:00:00")


def test_ingest_events_by_day_dedups_within_same_day_only(tmp_path):
    """回填入库：按发布日分批，同日与库内事件查重、合并源名；跨日同题不误合。"""
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    db.save_events([_ev_at("央行宣布降准0.5个百分点", "2026-07-08 09:00:00", source="新浪财经")])
    batch = [
        _ev_at("央行宣布降准0.5个百分点", "2026-07-08 09:05:00"),   # 与库内同日重复 → 合并源名
        _ev_at("涨停潮来袭", "2026-07-08 10:00:00"),
        _ev_at("涨停潮来袭!", "2026-07-08 10:01:00"),               # 批内同日重复
        _ev_at("天气晴朗", "2026-07-09 10:00:00"),
    ]
    n = ingest_events_by_day(batch, db, {"thresholds": {}}, KB)
    titles = sorted(e.title for e in db.get_events())
    assert titles == ["天气晴朗", "央行宣布降准0.5个百分点", "涨停潮来袭"]
    assert n == 2
    src = {e.title: e.source for e in db.get_events()}
    assert src["央行宣布降准0.5个百分点"] == "新浪财经/东方财富"
    assert all(e.score_detail is not None or e.score == 0 for e in db.get_events())
