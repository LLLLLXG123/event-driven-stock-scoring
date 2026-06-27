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


def test_build_messages_injects_evidence():
    from securities.analysis import build_messages
    e = NewsEvent(title="央行降准", content="正文", source="东方财富", url="u",
                  publish_time="t", fetched_at="t2")
    evidence = {"entity_level": {"label": "主体层级", "word": "央行",
                                 "tier": "国家核心", "where": "标题", "sub_score": 3.0}}
    msgs = build_messages(e, evidence=evidence)
    assert "规则打分依据" in msgs[1]["content"]
    assert "央行" in msgs[1]["content"]
    # 不传 evidence 时不出现该段
    assert "规则打分依据" not in build_messages(e)[1]["content"]


def test_format_evidence_skips_underscore_meta_keys():
    # score_detail 含 C3 注入的 _timeliness（无 label 等维度字段），证据格式化不应炸
    from securities.analysis import format_evidence
    evidence = {
        "entity_level": {"label": "主体层级", "word": "央行",
                         "tier": "国家核心", "where": "标题", "sub_score": 3.0},
        "_timeliness": {"base": 8.0, "freshness": 0.7,
                        "age_days": 30, "half_life_days": 60},
    }
    text = format_evidence(evidence)
    assert "主体层级=央行" in text
    assert "_timeliness" not in text
    assert "base" not in text


def test_system_prompt_contains_rubric_and_reason_fields():
    from securities.analysis import _SYSTEM
    assert "short_term_reason" in _SYSTEM
    assert "long_term_reason" in _SYSTEM
    assert "全市场级" in _SYSTEM


def test_analyze_event_parses_reasons():
    from securities.analysis import analyze_event

    class LLM:
        def chat(self, messages, temperature=0.3):
            return ('{"event_type":"货币政策","industry_chain":"A→B",'
                    '"beneficiaries":[],"losers":[],'
                    '"short_term_score":3,"short_term_reason":"流动性宽松提振情绪",'
                    '"long_term_score":1,"long_term_reason":"基本面影响有限",'
                    '"confidence":0.8}')

    e = NewsEvent(title="央行降准", content="", source="东方财富", url="u",
                  publish_time="t", fetched_at="t2", id=1)
    a = analyze_event(e, LLM(), now="2026-06-12T10:00:00")
    assert a.short_term_reason == "流动性宽松提振情绪"
    assert a.long_term_reason == "基本面影响有限"
