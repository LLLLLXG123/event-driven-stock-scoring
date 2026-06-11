import json
from securities.models import NewsEvent, Analysis
from securities.storage import Storage
from securities.pipeline import run_pipeline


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
    assert db.get_analysis_for_event(top.id) is not None
    others = [e for e in db.get_events() if e.title != "降准利好"]
    assert all(db.get_analysis_for_event(e.id) is None for e in others)


def test_pipeline_skips_already_analyzed(tmp_path):
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    llm = FakeLLM()
    raw_events = [ev("降准利好")]

    run_pipeline(raw_events, db, llm, CONFIG, KB)
    run_pipeline(raw_events, db, llm, CONFIG, KB)

    assert llm.calls == 1
