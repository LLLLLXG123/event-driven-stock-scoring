import pytest

from scripts.expand_knowledge_base import (parse_json_array, generate_candidates,
                                           judge_tier, expand_dimension)

DIM = {
    "label": "动作强度",
    "weight": 0.30,
    "tiers": [
        {"name": "正式生效", "score": 3.0, "words": ["印发", "签署"]},
        {"name": "传闻观点", "score": 0.5, "words": ["传闻"]},
    ],
}


class FakeLLM:
    """生成请求返回固定候选；回判请求按词返回档位。"""

    def chat(self, messages, temperature=0.3):
        prompt = messages[0]["content"]
        if "只输出 JSON 数组" in prompt:
            if "正式生效" in prompt:
                return '["颁布", "印发", "或将"]'   # 含已存在词"印发"
            return '["据悉"]'
        if '词语"颁布"' in prompt:
            return "正式生效"
        if '词语"或将"' in prompt:
            return "传闻观点"     # 与生成档位不一致 → 应被拒
        if '词语"据悉"' in prompt:
            return "传闻观点"
        return "无法判断"


def test_parse_json_array():
    assert parse_json_array('好的：["a", "b"]') == ["a", "b"]
    with pytest.raises(ValueError):
        parse_json_array("没有数组")


def test_generate_candidates_strips_and_returns_list():
    words = generate_candidates(FakeLLM(), "动作强度", DIM["tiers"][0], n=3)
    assert "颁布" in words


def test_judge_tier_returns_name():
    assert judge_tier(FakeLLM(), "动作强度", DIM["tiers"], "颁布") == "正式生效"


def test_expand_dimension_two_round_consistency():
    import copy
    dim = copy.deepcopy(DIM)
    added = expand_dimension(FakeLLM(), dim)
    assert added["正式生效"] == ["颁布"]       # "印发"已存在被跳过，"或将"回判不一致被拒
    assert added["传闻观点"] == ["据悉"]
    assert "颁布" in dim["tiers"][0]["words"]
    assert "或将" not in dim["tiers"][0]["words"]
