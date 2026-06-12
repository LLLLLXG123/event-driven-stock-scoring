from datetime import date

from securities.models import NewsEvent
from securities.views import filter_events


def make_event(id=1, title="央行降准", content="正文", score=5.0,
               publish_time="2026-06-11 09:00:00", fetched_at="2026-06-11T10:00:00"):
    return NewsEvent(
        id=id, title=title, content=content, source="东方财富", url=f"http://x/{id}",
        publish_time=publish_time, fetched_at=fetched_at, score=score,
    )


def test_filter_no_conditions_keeps_all():
    events = [make_event(id=1), make_event(id=2)]
    assert filter_events(events, analyzed_ids=set()) == events


def test_filter_keyword_matches_title_or_content():
    events = [
        make_event(id=1, title="央行降准", content="无关"),
        make_event(id=2, title="无关", content="谈到降准预期"),
        make_event(id=3, title="无关", content="无关"),
    ]
    got = filter_events(events, analyzed_ids=set(), keyword="降准")
    assert [e.id for e in got] == [1, 2]


def test_filter_keyword_case_insensitive():
    events = [make_event(id=1, title="LPR 下调")]
    assert filter_events(events, analyzed_ids=set(), keyword="lpr") == events


def test_filter_score_range_closed_interval():
    events = [make_event(id=1, score=3.0), make_event(id=2, score=5.0),
              make_event(id=3, score=8.0)]
    got = filter_events(events, analyzed_ids=set(), score_range=(5.0, 8.0))
    assert [e.id for e in got] == [2, 3]


def test_filter_only_analyzed():
    events = [make_event(id=1), make_event(id=2)]
    got = filter_events(events, analyzed_ids={2}, only_analyzed=True)
    assert [e.id for e in got] == [2]


def test_filter_date_range_inclusive():
    events = [
        make_event(id=1, publish_time="2026-06-10 09:00:00"),
        make_event(id=2, publish_time="2026-06-11 09:00:00"),
        make_event(id=3, publish_time="2026-06-12 09:00:00"),
    ]
    got = filter_events(events, analyzed_ids=set(),
                        date_range=(date(2026, 6, 11), date(2026, 6, 12)))
    assert [e.id for e in got] == [2, 3]


def test_filter_date_range_none_means_no_filter():
    events = [make_event(id=1, publish_time="坏数据")]
    assert filter_events(events, analyzed_ids=set(), date_range=None) == events


def test_filter_unparsable_publish_time_excluded_when_date_filter_active():
    events = [make_event(id=1, publish_time="坏数据"),
              make_event(id=2, publish_time="2026-06-11 09:00:00")]
    got = filter_events(events, analyzed_ids=set(),
                        date_range=(date(2026, 6, 1), date(2026, 6, 30)))
    assert [e.id for e in got] == [2]
