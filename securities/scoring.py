from typing import Any, Dict, List, Tuple

from securities.models import NewsEvent

# 仅正文命中的折扣：正文长、杂词多，命中可信度低于标题
CONTENT_DISCOUNT = 0.6
SCALE = 10  # 总分满分


def score_event(event: NewsEvent, kb: Dict[str, Any]) -> Tuple[float, Dict[str, Dict]]:
    """分维度打分：每维度取最高有效命中档，加权求和归一到 0~SCALE。

    返回 (总分, 证据链)。证据链结构见设计文档 §5。
    """
    total = 0.0
    evidence: Dict[str, Dict] = {}
    for key, dim in kb["dimensions"].items():
        best = None  # (有效档分, 词, 档名, 位置)
        for tier in dim["tiers"]:
            for w in tier["words"]:
                if w in event.title:
                    cand = (float(tier["score"]), w, tier["name"], "标题")
                elif w in event.content:
                    cand = (float(tier["score"]) * CONTENT_DISCOUNT, w, tier["name"], "正文")
                else:
                    continue
                if best is None or cand[0] > best[0]:
                    # 同分时保留先遇到的词（同档词语义相当）
                    best = cand
        if best is None:
            continue
        max_score = max(float(t["score"]) for t in dim["tiers"])
        total += float(dim["weight"]) * best[0] / max_score
        evidence[key] = {"label": dim["label"], "word": best[1], "tier": best[2],
                         "where": best[3], "sub_score": round(best[0], 2)}
    return round(total * SCALE, 2), evidence


def rank_events(events: List[NewsEvent], kb: Dict[str, Any]) -> List[NewsEvent]:
    for e in events:
        e.score, e.score_detail = score_event(e, kb)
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
