"""界面用的纯逻辑：筛选与概览统计。不依赖 streamlit，便于单测。"""
import re
from collections import Counter
from datetime import date
from typing import Dict, List, Optional, Set, Tuple

from securities.models import Analysis, NewsEvent


def filter_events(events: List[NewsEvent], analyzed_ids: Set[int],
                  keyword: str = "", score_range: Tuple[float, float] = (0.0, 10.0),
                  only_analyzed: bool = False,
                  date_range: Optional[Tuple[date, date]] = None) -> List[NewsEvent]:
    """按左栏四个条件过滤，保持原排序。date_range=None 表示不按日期过滤。"""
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
        if date_range is not None:
            d = _publish_date(e.publish_time)
            if d is None or not date_range[0] <= d <= date_range[1]:
                continue
        out.append(e)
    return out


def _publish_date(publish_time: str) -> Optional[date]:
    """ISO 串取日期部分；解析失败返回 None（启用日期筛选时这类脏数据被排除）。"""
    try:
        return date.fromisoformat(str(publish_time)[:10])
    except ValueError:
        return None
