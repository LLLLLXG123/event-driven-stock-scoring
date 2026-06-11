import copy
import pathlib

import pytest

from securities.models import NewsEvent
from securities.scoring import (score_event, rank_events,
                                load_knowledge_base, validate_knowledge_base)

# 锚定到项目根，pytest 在任意目录下跑都能找到词库
KB_PATH = str(pathlib.Path(__file__).resolve().parent.parent
              / "config" / "knowledge_base.yaml")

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


def test_load_real_knowledge_base():
    kb = load_knowledge_base(KB_PATH)
    assert "entity_level" in kb["dimensions"]
    weights = sum(d["weight"] for d in kb["dimensions"].values())
    assert abs(weights - 1.0) < 1e-6


def test_validate_rejects_bad_weight_sum():
    kb = copy.deepcopy(load_knowledge_base(KB_PATH))
    kb["dimensions"]["entity_level"]["weight"] = 0.9
    with pytest.raises(ValueError):
        validate_knowledge_base(kb)


def test_validate_rejects_missing_tiers():
    kb = copy.deepcopy(load_knowledge_base(KB_PATH))
    kb["dimensions"]["entity_level"]["tiers"] = []
    with pytest.raises(ValueError):
        validate_knowledge_base(kb)


def test_validate_rejects_missing_tier_field():
    kb = copy.deepcopy(load_knowledge_base(KB_PATH))
    del kb["dimensions"]["entity_level"]["tiers"][0]["score"]
    with pytest.raises(ValueError):
        validate_knowledge_base(kb)


def test_validate_rejects_empty_words():
    kb = copy.deepcopy(load_knowledge_base(KB_PATH))
    kb["dimensions"]["entity_level"]["tiers"][0]["words"] = []
    with pytest.raises(ValueError):
        validate_knowledge_base(kb)
