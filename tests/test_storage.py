from securities.models import NewsEvent, Analysis
from securities.storage import Storage


def make_event(title="央行降准"):
    return NewsEvent(
        title=title, content="正文", source="东方财富", url="http://x",
        publish_time="2026-06-08T09:00:00", fetched_at="2026-06-08T10:00:00",
        score=5.0,
    )


def test_save_and_get_events_roundtrip(tmp_path):
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    db.save_events([make_event("A"), make_event("B")])
    events = db.get_events()
    assert len(events) == 2
    assert events[0].id is not None
    assert {e.title for e in events} == {"A", "B"}


def test_save_events_dedupes_by_url_and_title(tmp_path):
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    db.save_events([make_event("A")])
    db.save_events([make_event("A")])   # 同 title+url，应去重
    assert len(db.get_events()) == 1


def test_save_and_get_analysis(tmp_path):
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    db.save_events([make_event("A")])
    eid = db.get_events()[0].id
    a = Analysis(
        event_id=eid, event_type="货币政策", industry_chain="银行→地产",
        beneficiaries=[{"name": "X", "code": "600000", "reason": "息差"}],
        losers=[], short_term_score=3.0, long_term_score=2.0,
        confidence=0.6, raw_llm="{}", created_at="2026-06-08T10:05:00",
    )
    db.save_analysis(a)
    got = db.get_analysis_for_event(eid)
    assert got is not None
    assert got.event_type == "货币政策"
    assert got.beneficiaries[0]["code"] == "600000"
