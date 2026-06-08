from datetime import datetime
from typing import List, Dict, Any, Optional

from securities.models import NewsEvent

# akshare 列名 → 我们字段 的映射（不同接口列名可能不同，集中在此便于调整）
_COLMAP = {
    "title": ["标题", "title", "新闻标题"],
    "content": ["摘要", "内容", "content", "新闻内容"],
    "publish_time": ["发布时间", "时间", "datetime", "ctime"],
    "url": ["链接", "url", "新闻链接"],
}


def _pick(row: Dict[str, Any], keys) -> str:
    for k in keys:
        if k in row and str(row[k]).strip():
            return str(row[k]).strip()
    return ""


def normalize_news(raw: List[Dict[str, Any]], source: str,
                   now: Optional[str] = None) -> List[NewsEvent]:
    """把任意来源的原始新闻 dict 列表归一化为 NewsEvent 列表。无标题的丢弃。"""
    if now is None:
        now = datetime.now().isoformat(timespec="seconds")
    events: List[NewsEvent] = []
    for row in raw:
        title = _pick(row, _COLMAP["title"])
        if not title:
            continue
        events.append(NewsEvent(
            title=title,
            content=_pick(row, _COLMAP["content"]),
            source=source,
            url=_pick(row, _COLMAP["url"]),
            publish_time=_pick(row, _COLMAP["publish_time"]),
            fetched_at=now,
        ))
    return events


def fetch_eastmoney() -> List[NewsEvent]:
    """抓东方财富全球财经快讯。跑时才碰网络，单测不调用本函数。

    注意：akshare 接口名/列名可能随版本变化。若 stock_info_global_em 不可用，
    可改用 ak.stock_info_cjzc_em（财经早餐）等，归一化逻辑复用 normalize_news。
    """
    import akshare as ak
    df = ak.stock_info_global_em()
    raw = df.to_dict("records")
    return normalize_news(raw, source="东方财富")
