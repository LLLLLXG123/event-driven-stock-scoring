import copy
import pathlib

import pytest

from securities.models import NewsEvent
from datetime import date

from securities.scoring import (score_event, rank_events,
                                load_knowledge_base, validate_knowledge_base,
                                freshness_factor, half_life_map, apply_timeliness)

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
            {"name": "货币政策", "score": 3.0, "words": ["降准"], "half_life_days": 60},
            {"name": "业绩经营", "score": 1.0, "words": ["涨停"], "half_life_days": 5},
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
    assert ranked[0].score_detail is not None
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


# ── 时效维度（C3）：榜单分 = 重要性 base × 时效因子 0.5^(age/half_life) ──────────

def _dated(title, publish, tier=None, score=5.0):
    e = NewsEvent(title=title, content="", source="x", url="u",
                  publish_time=publish, fetched_at="t")
    e.score = score
    e.score_detail = {"event_type": {"tier": tier}} if tier else {}
    return e


def test_half_life_map_extracted_from_kb():
    assert half_life_map(KB) == {"货币政策": 60, "业绩经营": 5}


def test_freshness_today_is_one():
    e = _dated("x", "2026-06-27", tier="货币政策")
    assert freshness_factor(e, date(2026, 6, 27), {"货币政策": 60}) == 1.0


def test_freshness_at_one_half_life_is_half():
    e = _dated("x", "2026-06-22", tier="业绩经营")     # 5 天前，半衰期 5
    assert freshness_factor(e, date(2026, 6, 27), {"业绩经营": 5}) == pytest.approx(0.5)


def test_freshness_unparsable_date_no_decay():
    e = _dated("x", "坏数据", tier="货币政策")
    assert freshness_factor(e, date(2026, 6, 27), {"货币政策": 60}) == 1.0


def test_freshness_unknown_tier_uses_default():
    e = _dated("x", "2026-06-13", tier="未知类型")      # 14 天前，default 14 → 0.5
    assert freshness_factor(e, date(2026, 6, 27), {},
                            default_half_life_days=14) == pytest.approx(0.5)


def test_apply_timeliness_combines_score_and_sorts():
    # 货币政策大新闻(base8,半衰期60)30天前 vs 普通业绩(base3,半衰期5)今天
    old_big = _dated("货币政策", "2026-05-28", tier="货币政策", score=8.0)
    new_small = _dated("业绩", "2026-06-27", tier="业绩经营", score=3.0)
    out = apply_timeliness([new_small, old_big], date(2026, 6, 27),
                           {"货币政策": 60, "业绩经营": 5})
    assert out[0].title == "货币政策"                  # 30天前的大事仍排前
    assert out[0].score == pytest.approx(5.66, abs=0.05)   # 8 × 0.5^0.5
    assert out[1].score == 3.0                          # 今天的小事
    # 拆解记入 _timeliness 供详情区透明展示，base 保留
    assert out[0].score_detail is not None
    assert out[0].score_detail["_timeliness"]["base"] == 8.0
    assert out[0].score_detail["_timeliness"]["age_days"] == 30


# ── 评分 v3（修订稿 §19 预注册：R1 已发生事实档 / R2 新浪全文型拆题 / L 正文导语 120 字）──
from securities.scoring import score_event_v3, v3_text

KB_V3_PATH = str(pathlib.Path(__file__).resolve().parent.parent
                 / "config" / "knowledge_base_v3.yaml")
R1_WORDS = ["价格上涨", "价格下跌", "价格上调", "价格下调", "价格大涨", "价格大跌", "价格飙升",
            "价格暴跌", "涨价", "降价", "提价", "调价", "限价", "停产", "复产", "满产", "投产",
            "扩产", "减产", "限产", "断供", "停供", "缺货", "紧缺", "短缺", "供不应求", "供过于求"]


def test_v3_text_r2_splits_bracket_headline():
    text = "【罗马仕再变更股东】天眼查App显示，近日深圳罗马仕科技发生工商变更"
    e = ev(text, text)
    assert v3_text(e) == ("罗马仕再变更股东", "天眼查App显示，近日深圳罗马仕科技发生工商变更")


def test_v3_text_r2_no_bracket_means_no_title():
    text = "布伦特原油突破73美元/桶，日内涨1.40%。"
    assert v3_text(ev(text, text)) == ("", text)


def test_v3_text_r2_bracket_must_close_within_80_chars():
    text = "【" + "长" * 90 + "】正文"
    assert v3_text(ev(text, text)) == ("", text[:120])


def test_v3_text_lead_truncates_content_only():
    e = ev("央行降准", "甲" * 200)
    assert v3_text(e) == ("央行降准", "甲" * 120)
    assert v3_text(e, r2=False, lead=False) == ("央行降准", "甲" * 200)


def test_v3_lead_drops_late_content_hits():
    e = ev("某消息", "甲" * 130 + "国务院印发")
    assert score_event(e, KB)[0] > 0            # v2：正文全文都计
    assert score_event_v3(e, KB)[0] == 0        # v3：只看正文前 120 字


def test_score_event_v2_unchanged_by_v3():
    """v2 行为冻结：同一事件 v2 结果与引入 v3 前一致（与上方既有用例同口径）。"""
    assert score_event(ev("国务院印发降准方案 A股"), KB)[0] == 10.0


def test_kb_v3_file_adds_frozen_fact_tier_and_keeps_rest():
    kb2, kb3 = load_knowledge_base(KB_PATH), load_knowledge_base(KB_V3_PATH)
    tiers = kb3["dimensions"]["action_strength"]["tiers"]
    fact = [t for t in tiers if t["name"] == "已发生事实"]
    assert len(fact) == 1 and fact[0]["score"] == 3.0 and fact[0]["words"] == R1_WORDS
    # 除新增档外与 v2 完全一致
    rest = [t for t in tiers if t["name"] != "已发生事实"]
    assert rest == kb2["dimensions"]["action_strength"]["tiers"]
    for k in ["entity_level", "event_type", "impact_scope"]:
        assert kb3["dimensions"][k] == kb2["dimensions"][k]


def test_score_event_v3_hits_fact_tier():
    kb3 = load_knowledge_base(KB_V3_PATH)
    s, ev3 = score_event_v3(ev("全国猪肉价格上涨 多地供不应求"), kb3)
    assert ev3["action_strength"]["tier"] == "已发生事实" and s > 0
