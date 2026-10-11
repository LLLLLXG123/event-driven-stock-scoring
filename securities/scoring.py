from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from securities.models import NewsEvent

DEFAULT_HALF_LIFE_DAYS = 14  # 未命中事件类型时的兜底半衰期

# 仅正文命中的折扣：正文长、杂词多，命中可信度低于标题
CONTENT_DISCOUNT = 0.6
SCALE = 10  # 总分满分


def score_event(event: NewsEvent, kb: Dict[str, Any]) -> Tuple[float, Dict[str, Dict]]:
    """分维度打分（v2，行为冻结——M2c 复制检验依赖它，见修订稿 §16）：每维度取最高有效
    命中档，加权求和归一到 0~SCALE。返回 (总分, 证据链)。证据链结构见设计文档 §5。
    """
    return _score_text(event.title or "", event.content or "", kb)


# ── 评分 v3（修订稿 §19 预注册）：R1 在词库 config/knowledge_base_v3.yaml；R2、L 在取文本这一步 ──
LEAD_CHARS = 120          # L：正文只看导语前 120 字
BRACKET_MAX = 80          # R2：新浪全文型条目的【标题】右括号须出现在前 80 字内


def v3_text(event: NewsEvent, r2: bool = True, lead: bool = True) -> Tuple[str, str]:
    """v3 计分用的 (标题, 正文)。

    R2：标题与正文相同（新浪用全文充当标题）时，以【…】开头且右括号在前 80 字内则括号内作标题、
        其余作正文；否则视为无标题、全文按正文计。L：正文截到前 120 字。r2/lead 开关供消融分析。
    """
    title, content = event.title or "", event.content or ""
    if r2 and title.strip() and title.strip() == content.strip():
        text = content.strip()
        j = text.find("】") if text.startswith("【") else -1
        if 0 < j < BRACKET_MAX:
            title, content = text[1:j], text[j + 1:]
        else:
            title, content = "", text
    if lead:
        content = content[:LEAD_CHARS]
    return title, content


def score_event_v3(event: NewsEvent, kb_v3: Dict[str, Any],
                   r2: bool = True, lead: bool = True) -> Tuple[float, Dict[str, Dict]]:
    """评分 v3：v3 词库（含 R1"已发生事实"档）+ v3_text（R2、L）。打分规则与 v2 相同。"""
    return _score_text(*v3_text(event, r2=r2, lead=lead), kb_v3)


def _score_text(title: str, content: str, kb: Dict[str, Any]) -> Tuple[float, Dict[str, Dict]]:
    total = 0.0
    evidence: Dict[str, Dict] = {}
    for key, dim in kb["dimensions"].items():
        best = None  # (有效档分, 词, 档名, 位置)
        for tier in dim["tiers"]:
            for w in tier["words"]:
                if w in title:
                    cand = (float(tier["score"]), w, tier["name"], "标题")
                elif w in content:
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


# ── 时效维度（C3）：榜单分 = 重要性 base × 时效因子，时效按「当天」动态算 ──────────

def half_life_map(kb: Dict[str, Any]) -> Dict[str, float]:
    """从知识库的事件类型档提取 {档名: 半衰期天数}。没标 half_life_days 的档不计入。"""
    et = (kb or {}).get("dimensions", {}).get("event_type", {})
    return {t["name"]: float(t["half_life_days"])
            for t in et.get("tiers", []) if t.get("half_life_days")}


def _safe_date(s: Any) -> Optional[date]:
    """ISO 串取日期部分；解析失败返回 None。"""
    try:
        return date.fromisoformat(str(s)[:10])
    except (ValueError, TypeError):
        return None


def freshness_factor(event: NewsEvent, today: date, hl_map: Dict[str, float],
                     default_half_life_days: float = DEFAULT_HALF_LIFE_DAYS) -> float:
    """时效因子 = 0.5^(age/half_life) ∈ (0,1]。

    half_life 取事件命中的事件类型档（event.score_detail['event_type']['tier']）对应
    的半衰期，未命中或不在 hl_map 时用 default。发布日解析不出 → 返回 1.0（不衰减，
    避免脏数据被误杀）。用命中档名 + hl_map 实时查，旧数据无需重打分即可按类型衰减。
    """
    d = _safe_date(event.publish_time)
    if d is None:
        return 1.0
    age = max(0, (today - d).days)
    tier = ((event.score_detail or {}).get("event_type") or {}).get("tier")
    hl = hl_map.get(tier or "", default_half_life_days)
    if hl <= 0:
        return 1.0
    return 0.5 ** (age / hl)


def apply_timeliness(events: List[NewsEvent], today: date, hl_map: Dict[str, float],
                     default_half_life_days: float = DEFAULT_HALF_LIFE_DAYS
                     ) -> List[NewsEvent]:
    """按当天把每条的 score 改成「重要性 × 时效因子」综合分并降序重排。

    base（原 score=纯重要性）连同 age/半衰期/时效因子记入 score_detail['_timeliness']
    供详情区透明展示。原地修改传入对象（来自 db 查询的新对象，不影响库内 base）。
    """
    for e in events:
        base = e.score
        fresh = freshness_factor(e, today, hl_map, default_half_life_days)
        e.score = round(base * fresh, 2)
        d = _safe_date(e.publish_time)
        tier = ((e.score_detail or {}).get("event_type") or {}).get("tier")
        e.score_detail = {**(e.score_detail or {}), "_timeliness": {
            "base": base,
            "freshness": round(fresh, 3),
            "age_days": (today - d).days if d else None,
            "half_life_days": hl_map.get(tier or "", default_half_life_days),
        }}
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
