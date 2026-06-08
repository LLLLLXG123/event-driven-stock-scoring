import json
from securities.models import NewsEvent, Analysis
from securities.storage import Storage
from securities.pipeline import run_pipeline


CONFIG = {
    "base_score": 1.0,
    "source_weights": {"东方财富": 1.0},
    "keyword_weights": {"降准": 3.0, "涨停": 1.0},
    "top_n": 1,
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

    run_pipeline(raw_events, db, llm, CONFIG)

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

    run_pipeline(raw_events, db, llm, CONFIG)
    run_pipeline(raw_events, db, llm, CONFIG)

    assert llm.calls == 1
