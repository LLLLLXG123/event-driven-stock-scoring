from datetime import date
from typing import Optional

from securities.models import Analysis, NewsEvent
from securities.views import (direction_info, filter_events, overview_stats,
                              paginate_events)


def test_direction_info_default_threshold():
    assert direction_info(3.0) == ("偏利好", "pos")
    assert direction_info(-3.0) == ("偏利空", "neg")
    assert direction_info(1.0) == ("中性/影响有限", "neu")


def test_direction_info_threshold_tunable():
    # strong 调到 4：±3 落入中性区
    assert direction_info(3.0, strong=4.0)[1] == "neu"
    assert direction_info(-3.0, strong=4.0)[1] == "neu"
    assert direction_info(4.0, strong=4.0)[1] == "pos"


def make_event(id=1, title="央行降准", content="正文", score=5.0,
               publish_time="2026-06-11 09:00:00", fetched_at: Optional[str] = "2026-06-11T10:00:00"):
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


def make_analysis(event_id=1, industry_chain="环保→新能源"):
    return Analysis(
        event_id=event_id, event_type="政策", industry_chain=industry_chain,
        beneficiaries=[], losers=[], short_term_score=1.0, long_term_score=1.0,
        confidence=0.5, raw_llm="{}", created_at="2026-06-12T10:00:00",
    )


def test_overview_counts_and_buckets():
    events = [
        make_event(id=1, score=8.08, fetched_at="2026-06-12T10:00:00"),
        make_event(id=2, score=5.0, fetched_at="2026-06-11T10:00:00"),
        make_event(id=3, score=0.0, fetched_at="2026-06-12T09:00:00"),
    ]
    stats = overview_stats(events, analyzed_ids={1}, analyses=[],
                           today=date(2026, 6, 12))
    assert stats["total"] == 3
    assert stats["analyzed"] == 1
    assert stats["today_new"] == 2
    assert stats["score_buckets"][8] == 1   # 8.08 落在 8 分桶
    assert stats["score_buckets"][5] == 1
    assert stats["score_buckets"][0] == 1
    assert stats["last_fetched"] == "2026-06-12T10:00:00"


def test_overview_hot_chains_split_and_rank():
    analyses = [
        make_analysis(event_id=1, industry_chain="环保→新能源→绿色制造"),
        make_analysis(event_id=2, industry_chain="新能源、锂电池"),
        make_analysis(event_id=3, industry_chain="新能源 -> 光伏"),
    ]
    stats = overview_stats([], analyzed_ids=set(), analyses=analyses,
                           today=date(2026, 6, 12))
    assert stats["hot_chains"][0] == ("新能源", 3)
    assert len(stats["hot_chains"]) <= 5


def test_overview_empty_inputs():
    stats = overview_stats([], analyzed_ids=set(), analyses=[],
                           today=date(2026, 6, 12))
    assert stats["total"] == 0
    assert stats["hot_chains"] == []
    assert stats["last_fetched"] is None


def test_overview_none_fetched_at_skipped():
    events = [make_event(id=1, fetched_at=None),
              make_event(id=2, fetched_at="2026-06-12T10:00:00")]
    stats = overview_stats(events, analyzed_ids=set(), analyses=[],
                           today=date(2026, 6, 12))
    assert stats["total"] == 2
    assert stats["today_new"] == 1
    assert stats["last_fetched"] == "2026-06-12T10:00:00"


def test_overview_negative_score_clamped_to_bucket_zero():
    events = [make_event(id=1, score=-1.5)]
    stats = overview_stats(events, analyzed_ids=set(), analyses=[],
                           today=date(2026, 6, 12))
    assert stats["score_buckets"][0] == 1
    assert stats["score_buckets"][10] == 0


def test_filter_sources_matches_merged_field():
    events = [make_event(id=1), make_event(id=2)]
    events[0].source = "财联社/东方财富"
    events[1].source = "新浪财经"
    got = filter_events(events, analyzed_ids=set(), sources={"东方财富"})
    assert [e.id for e in got] == [1]


def test_filter_sources_none_means_no_filter():
    events = [make_event(id=1)]
    assert filter_events(events, analyzed_ids=set(), sources=None) == events


def test_paginate_truncates_and_reports_remaining():
    # 渲染量限制：超过可见数时只取前 N 条，并报告还剩多少（供「加载更多」）
    events = [make_event(id=i) for i in range(1, 6)]  # 5 条
    visible, remaining = paginate_events(events, 3)
    assert [e.id for e in visible] == [1, 2, 3]
    assert remaining == 2


def test_paginate_count_ge_total_returns_all_no_remaining():
    events = [make_event(id=1), make_event(id=2)]
    visible, remaining = paginate_events(events, 5)
    assert visible == events
    assert remaining == 0


def test_paginate_exact_boundary_no_remaining():
    events = [make_event(id=1), make_event(id=2), make_event(id=3)]
    visible, remaining = paginate_events(events, 3)
    assert visible == events
    assert remaining == 0


def test_paginate_empty_list():
    visible, remaining = paginate_events([], 30)
    assert visible == []
    assert remaining == 0


from securities.views import base_score, materiality_tier, tier_counts

TH = {"major": 6.05, "notable": 3.50}


def test_base_score_prefers_timeliness_base():
    """档位按重要性原分算，不受时效衰减影响。"""
    e = make_event(score=2.0)
    e.score_detail = {"_timeliness": {"base": 7.0, "freshness": 0.3}}
    assert base_score(e) == 7.0
    assert base_score(make_event(score=4.2)) == 4.2


def test_materiality_tier_boundaries_inclusive():
    assert materiality_tier(6.05, TH) == "重大"
    assert materiality_tier(6.04, TH) == "值得关注"
    assert materiality_tier(3.50, TH) == "值得关注"
    assert materiality_tier(3.49, TH) == "一般"
    assert materiality_tier(0.0, TH) == "一般"


def test_filter_by_tiers_uses_base_score():
    hi, mid, lo = make_event(id=1, score=1.0), make_event(id=2, score=4.0), make_event(id=3, score=1.0)
    hi.score_detail = {"_timeliness": {"base": 8.0}}       # 时效衰减后排序分低，但仍属重大
    got = filter_events([hi, mid, lo], analyzed_ids=set(), tiers={"重大"}, tier_thresholds=TH)
    assert [e.id for e in got] == [1]
    got = filter_events([hi, mid, lo], analyzed_ids=set(), tiers=None, tier_thresholds=TH)
    assert len(got) == 3


def test_tier_counts_ordered():
    evs = [make_event(id=i, score=s) for i, s in enumerate([7.0, 4.0, 4.5, 1.0])]
    assert tier_counts(evs, TH) == {"重大": 1, "值得关注": 2, "一般": 1}


from securities.views import novelty_label


def test_novelty_label_threshold():
    assert novelty_label(0.49) == "跟进报道"
    assert novelty_label(0.5) == "首发"
    assert novelty_label(None) is None
