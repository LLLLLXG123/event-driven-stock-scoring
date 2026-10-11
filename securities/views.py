"""界面用的纯逻辑：筛选与概览统计。不依赖 streamlit，便于单测。"""
import re
from collections import Counter
from datetime import date
from typing import Any, Dict, List, Optional, Set, Tuple

from securities.models import Analysis, NewsEvent


def direction_info(score: float, strong: float = 2.0) -> Tuple[str, str]:
    """把 -5~+5 的分数翻译成 (文字标注, CSS 类名)。
    |score| >= strong 标偏利好/偏利空，之间为中性。strong 运行时由 config 注入。"""
    if score >= strong:
        return "偏利好", "pos"
    if score <= -strong:
        return "偏利空", "neg"
    return "中性/影响有限", "neu"


TIER_ORDER = ["重大", "值得关注", "一般"]
# config/scoring.yaml 缺 tiers 时的兜底阈值（与配置同值：窗口内前 1% / 前 10%）
DEFAULT_TIERS = {"major": 6.05, "notable": 3.50}


# 新颖度低于此值判为"跟进报道"（与修订稿 §18 的描述统计口径一致）；只作阅读参考，不影响档位
FOLLOWUP_THRESHOLD = 0.5


def novelty_label(novelty: Optional[float]) -> Optional[str]:
    """新颖度 → "首发" / "跟进报道"；未知 → None。"""
    if novelty is None:
        return None
    return "跟进报道" if novelty < FOLLOWUP_THRESHOLD else "首发"


def base_score(e: NewsEvent) -> float:
    """重要性原分：有时效拆解时取 _timeliness.base（时效只影响排序，不影响档位）。"""
    t = (e.score_detail or {}).get("_timeliness") or {}
    return float(t.get("base", e.score))


def materiality_tier(score: float, thresholds: Dict[str, float]) -> str:
    """原分 → 显著性档位。阈值见 config/scoring.yaml 的 tiers（理论修订稿 §15.4 第 1 项）：
    重大 = 窗口内前 1%（M2c 高分线），值得关注 = 前 10%，其余一般。边界含等号。"""
    if score >= thresholds["major"]:
        return "重大"
    if score >= thresholds["notable"]:
        return "值得关注"
    return "一般"


def tier_counts(events: List[NewsEvent], thresholds: Dict[str, float]) -> Dict[str, int]:
    """各档位事件数，按 TIER_ORDER 排列（概览用）。"""
    c = Counter(materiality_tier(base_score(e), thresholds) for e in events)
    return {t: c.get(t, 0) for t in TIER_ORDER}


def filter_events(events: List[NewsEvent], analyzed_ids: Set[int],
                  keyword: str = "", score_range: Tuple[float, float] = (0.0, 10.0),
                  only_analyzed: bool = False,
                  sources: Optional[Set[str]] = None,
                  date_range: Optional[Tuple[date, date]] = None,
                  tiers: Optional[Set[str]] = None,
                  tier_thresholds: Optional[Dict[str, float]] = None) -> List[NewsEvent]:
    """按左栏条件过滤，保持原排序。sources/date_range/tiers 为 None 表示不过滤该项。
    tiers 按重要性原分判档（需同时传 tier_thresholds）。"""
    kw = (keyword or "").strip().lower()
    lo, hi = score_range
    out = []
    for e in events:
        if kw and kw not in e.title.lower() and kw not in (e.content or "").lower():
            continue
        if not lo <= e.score <= hi:
            continue
        if only_analyzed and e.id not in analyzed_ids:
            continue
        if tiers is not None and tier_thresholds is not None:
            if materiality_tier(base_score(e), tier_thresholds) not in tiers:
                continue
        if sources is not None:
            # source 可能是合并值（"财联社/东方财富"），拆开后任一命中即保留
            if not set(str(e.source or "").split("/")) & sources:
                continue
        if date_range is not None:
            d = _publish_date(e.publish_time)
            if d is None or not date_range[0] <= d <= date_range[1]:
                continue
        out.append(e)
    return out


def paginate_events(events: List[NewsEvent],
                    visible_count: int) -> Tuple[List[NewsEvent], int]:
    """渲染量限制：只取前 visible_count 条用于渲染，返回 (可见列表, 还剩多少)。

    Streamlit 每次点击都整页 rerun 重建全部按钮，列表一大就卡（见
    docs/2026-06-27 体检 A4）。中栏改为默认只渲染前 N 条，剩余数供「加载更多」。
    visible_count >= 列表长度时返回全部、剩余 0。
    """
    n = max(0, visible_count)
    visible = events[:n]
    remaining = max(0, len(events) - n)
    return visible, remaining


def _publish_date(publish_time: str) -> Optional[date]:
    """ISO 串取日期部分；解析失败返回 None（启用日期筛选时这类脏数据被排除）。"""
    try:
        return date.fromisoformat(str(publish_time)[:10])
    except ValueError:
        return None


# 产业链字段里的分隔符：箭头（全角/ASCII）、顿号、逗号
_CHAIN_SEP = re.compile(r"→|->|、|，|,")


def overview_stats(events: List[NewsEvent], analyzed_ids: Set[int],
                   analyses: List[Analysis], today: date) -> Dict[str, Any]:
    """右栏概览。events/analyses 应是筛选后的结果，口径跟随筛选。"""
    buckets = [0] * 11
    today_new = 0
    last_fetched = None
    for e in events:
        buckets[max(0, min(int(e.score), 10))] += 1
        fetched = e.fetched_at
        if not fetched:  # None 或空串跳过 today_new 与 last_fetched 统计
            continue
        fetched = str(fetched)
        if fetched[:10] == today.isoformat():
            today_new += 1
        if last_fetched is None or fetched > last_fetched:
            last_fetched = fetched
    chains: Counter = Counter()
    for a in analyses:
        for part in _CHAIN_SEP.split(a.industry_chain or ""):
            part = part.strip()
            if part:
                chains[part] += 1
    return {
        "total": len(events),
        "analyzed": sum(1 for e in events if e.id in analyzed_ids),
        "today_new": today_new,
        "score_buckets": buckets,
        "hot_chains": chains.most_common(5),
        "last_fetched": last_fetched,
    }
