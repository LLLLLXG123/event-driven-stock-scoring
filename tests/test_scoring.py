from securities.models import NewsEvent
from securities.scoring import score_event, rank_events


CONFIG = {
    "base_score": 1.0,
    "source_weights": {"东方财富": 1.0},
    "keyword_weights": {"降准": 3.0, "改革": 3.0, "涨停": 1.0},
    "top_n": 2,
}


def ev(title, content="", source="东方财富"):
    return NewsEvent(title=title, content=content, source=source, url="u",
                     publish_time="t", fetched_at="t2")


def test_score_adds_keyword_weights():
    e = ev("央行降准并推进改革")
    # base 1.0 + 降准 3.0 + 改革 3.0 + 来源 1.0 = 8.0
    assert score_event(e, CONFIG) == 8.0


def test_score_no_keyword_is_base_plus_source():
    e = ev("今日天气晴朗")
    assert score_event(e, CONFIG) == 2.0  # base 1.0 + 来源 1.0


def test_rank_sorts_desc_and_sets_score_field():
    events = [ev("天气晴朗"), ev("降准利好"), ev("涨停潮")]
    ranked = rank_events(events, CONFIG)
    assert ranked[0].title == "降准利好"
    assert ranked[0].score == 5.0      # 1+3+1
    assert ranked[0].score >= ranked[1].score >= ranked[2].score
