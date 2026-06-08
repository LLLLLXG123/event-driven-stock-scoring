from securities.models import NewsEvent, Analysis


def test_news_event_defaults():
    e = NewsEvent(
        title="央行宣布降准",
        content="正文",
        source="东方财富",
        url="http://x",
        publish_time="2026-06-08T09:00:00",
        fetched_at="2026-06-08T10:00:00",
    )
    assert e.score == 0.0
    assert e.id is None


def test_analysis_holds_structured_fields():
    a = Analysis(
        event_id=1,
        event_type="货币政策",
        industry_chain="银行→地产→建材",
        beneficiaries=[{"name": "某银行", "code": "600000", "reason": "息差"}],
        losers=[],
        short_term_score=3.0,
        long_term_score=2.0,
        confidence=0.6,
        raw_llm="{...}",
        created_at="2026-06-08T10:05:00",
    )
    assert a.beneficiaries[0]["code"] == "600000"
    assert a.id is None
