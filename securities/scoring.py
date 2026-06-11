from typing import List, Dict, Any

from securities.models import NewsEvent


def score_event(event: NewsEvent, config: Dict[str, Any]) -> float:
    score = float(config.get("base_score", 1.0))
    score += float(config.get("source_weights", {}).get(event.source, 0.0))
    text = f"{event.title} {event.content}"
    for kw, w in config.get("keyword_weights", {}).items():
        if kw in text:
            score += float(w)
    return score


def rank_events(events: List[NewsEvent], config: Dict[str, Any]) -> List[NewsEvent]:
    for e in events:
        e.score = score_event(e, config)
    return sorted(events, key=lambda e: e.score, reverse=True)


def load_knowledge_base(path: str) -> Dict[str, Any]:
    """读取并校验 v2 知识库。yaml 按项目惯例在函数内 import。"""
    import yaml
    with open(path, encoding="utf-8") as f:
        kb = yaml.safe_load(f)
    validate_knowledge_base(kb)
    return kb


def validate_knowledge_base(kb: Dict[str, Any]) -> None:
    dims = kb.get("dimensions")
    if not dims:
        raise ValueError("知识库缺少 dimensions")
    total_w = 0.0
    for key, dim in dims.items():
        for field in ("label", "weight", "tiers"):
            if field not in dim:
                raise ValueError(f"维度 {key} 缺少字段 {field}")
        if not dim["tiers"]:
            raise ValueError(f"维度 {key} 没有档位")
        for tier in dim["tiers"]:
            for field in ("name", "score", "words"):
                if field not in tier:
                    raise ValueError(f"维度 {key} 档位缺少字段 {field}")
            if not tier["words"]:
                raise ValueError(f"维度 {key} 档位 {tier['name']} 的词表为空")
        total_w += float(dim["weight"])
    if abs(total_w - 1.0) > 1e-6:
        raise ValueError(f"维度权重之和应为 1.0，当前 {total_w}")
