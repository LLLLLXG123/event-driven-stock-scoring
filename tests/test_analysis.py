import json
from securities.models import NewsEvent
from securities.analysis import build_messages, parse_response, analyze_event


def ev():
    return NewsEvent(id=7, title="央行降准", content="释放流动性", source="东方财富",
                     url="u", publish_time="t", fetched_at="t2")


def test_build_messages_includes_event_text():
    msgs = build_messages(ev())
    assert msgs[0]["role"] == "system"
    assert "央行降准" in msgs[1]["content"]


def test_parse_response_extracts_json_even_with_codefence():
    text = '```json\n{"event_type":"货币政策","industry_chain":"银行→地产",' \
           '"beneficiaries":[{"name":"X","code":"600000","reason":"息差"}],' \
           '"losers":[],"short_term_score":3,"long_term_score":2,"confidence":0.6}\n```'
    d = parse_response(text)
    assert d["event_type"] == "货币政策"
    assert d["beneficiaries"][0]["code"] == "600000"


def test_parse_response_raises_on_garbage():
    import pytest
    with pytest.raises(ValueError):
        parse_response("这里没有任何JSON")


def test_analyze_event_returns_analysis(monkeypatch):
    payload = {
        "event_type": "货币政策", "industry_chain": "银行→地产",
        "beneficiaries": [{"name": "X", "code": "600000", "reason": "息差"}],
        "losers": [], "short_term_score": 3, "long_term_score": 2,
        "confidence": 0.6,
    }

    class FakeLLM:
        def chat(self, messages, temperature=0.3):
            return json.dumps(payload, ensure_ascii=False)

    a = analyze_event(ev(), FakeLLM(), now="2026-06-08T10:05:00")
    assert a.event_id == 7
    assert a.event_type == "货币政策"
    assert a.short_term_score == 3
    assert a.confidence == 0.6
    assert a.created_at == "2026-06-08T10:05:00"
