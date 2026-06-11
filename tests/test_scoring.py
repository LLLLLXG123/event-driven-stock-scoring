import copy
import pathlib

import pytest

from securities.models import NewsEvent
from securities.scoring import (score_event, rank_events,
                                load_knowledge_base, validate_knowledge_base)

# 锚定到项目根，pytest 在任意目录下跑都能找到词库
KB_PATH = str(pathlib.Path(__file__).resolve().parent.parent
              / "config" / "knowledge_base.yaml")

KB = {
    "dimensions": {
        "entity_level": {"label": "主体层级", "weight": 0.30, "tiers": [
            {"name": "国家核心", "score": 3.0, "words": ["国务院", "央行"]},
            {"name": "机构个人", "score": 0.5, "words": ["专家"]},
        ]},
        "action_strength": {"label": "动作强度", "weight": 0.30, "tiers": [
            {"name": "正式生效", "score": 3.0, "words": ["印发", "降准"]},
            {"name": "传闻观点", "score": 0.5, "words": ["建议"]},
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


def ev(title, content=""):
    return NewsEvent(title=title, content=content, source="东方财富", url="u",
                     publish_time="t", fetched_at="t2")


def test_full_title_hits_reach_ten():
    score, evidence = score_event(ev("央行降准落地 A股迎利好"), KB)
    # entity 3/3*0.30 + action(降准命中正式生效) 3/3*0.30 + type 3/3*0.25 + scope 2/2*0.15 = 1.0
    assert score == 10.0
    assert evidence["entity_level"]["word"] == "央行"
    assert evidence["entity_level"]["where"] == "标题"


def test_dimension_takes_max_not_sum():
    score, _ = score_event(ev("国务院与央行联合表态"), KB)
    # 仅主体层级一个维度命中，两词不叠加：0.30 × (3.0/3.0) × 10 = 3.0
    assert score == 3.0


def test_content_hit_discounted():
    score, evidence = score_event(ev("今日要闻", "国务院发布通知"), KB)
    assert score == pytest.approx(10 * 0.30 * 0.6)  # 1.8
    assert evidence["entity_level"]["where"] == "正文"


def test_title_beats_higher_tier_in_content_only_by_effective_score():
    # 比较的是原始有效分：标题"专家" effective=0.5，正文"国务院" effective=3.0×0.6=1.8，取高者
    _, evidence = score_event(ev("专家解读", "国务院印发文件"), KB)
    assert evidence["entity_level"]["word"] == "国务院"
    assert evidence["entity_level"]["sub_score"] == 1.8  # 存的是折后有效分


def test_same_word_in_title_and_content_counts_as_title():
    _, evidence = score_event(ev("央行发声", "央行降准细节待定"), KB)
    assert evidence["entity_level"]["where"] == "标题"
    assert evidence["entity_level"]["sub_score"] == 3.0  # 不打正文折扣


def test_no_hit_scores_zero():
    score, evidence = score_event(ev("今天天气不错"), KB)
    assert score == 0.0
    assert evidence == {}


def test_rank_sorts_desc_and_sets_detail():
    events = [ev("天气晴朗"), ev("央行降准落地 A股迎利好"), ev("涨停潮")]
    ranked = rank_events(events, KB)
    assert ranked[0].title == "央行降准落地 A股迎利好"
    assert ranked[0].score == 10.0
    assert ranked[0].score_detail["event_type"]["tier"] == "货币政策"
    assert ranked[0].score >= ranked[1].score >= ranked[2].score


# ── 以下 5 个测试保持原样 ──────────────────────────────────────────────────────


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
