import logging
from datetime import datetime
from typing import List, Dict, Any, Optional

from securities.models import NewsEvent

logger = logging.getLogger(__name__)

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


def _merge_date_time_cols(raw: List[Dict[str, Any]],
                          date_col: str = "发布日期", time_col: str = "发布时间"):
    """财联社接口的日期/时间是两列，拼成一列 "YYYY-MM-DD HH:MM:SS" 供归一化。原地修改。"""
    for row in raw:
        d = str(row.get(date_col, "")).strip()
        t = str(row.get(time_col, "")).strip()
        if d:
            row[time_col] = f"{d} {t}".strip()
    return raw


def _fill_title_from_content(raw: List[Dict[str, Any]]):
    """新浪快讯无独立标题列，用内容充当标题（normalize_news 丢弃无标题行）。原地修改。"""
    for row in raw:
        if not str(row.get("标题", "")).strip():
            row["标题"] = str(row.get("内容", "")).strip()
    return raw


def fetch_cls() -> List[NewsEvent]:
    """财联社电报。跑时才碰网络，单测不调用。"""
    import akshare as ak
    raw = ak.stock_info_global_cls(symbol="全部").to_dict("records")
    return normalize_news(_merge_date_time_cols(raw), source="财联社")


def fetch_ths() -> List[NewsEvent]:
    """同花顺快讯。跑时才碰网络，单测不调用。"""
    import akshare as ak
    raw = ak.stock_info_global_ths().to_dict("records")
    return normalize_news(raw, source="同花顺")


def fetch_sina() -> List[NewsEvent]:
    """新浪财经环球快讯。跑时才碰网络，单测不调用。"""
    import akshare as ak
    raw = ak.stock_info_global_sina().to_dict("records")
    return normalize_news(_fill_title_from_content(raw), source="新浪财经")


# 源名 → 抓取函数。配置项 sources 用这里的中文名开关各源（见 config/scoring.yaml）。
_FETCHER_REGISTRY = {
    "东方财富": fetch_eastmoney,
    "财联社": fetch_cls,
    "同花顺": fetch_ths,
    "新浪财经": fetch_sina,
}
# 抓全部源时的顺序来源；也是单测 monkeypatch 的接缝。
_FETCHERS = list(_FETCHER_REGISTRY.values())


def fetch_all(enabled: Optional[set] = None) -> List[NewsEvent]:
    """依次抓数据源；单源失败打印警告继续，不让一家挂掉全军覆没。

    enabled=None 抓全部（顺序按 _FETCHERS）；传入源名集合时只抓其中被启用的，
    用于在 config 里临时关掉失效的源（如财联社接口 404 时避免 akshare 反复重试拖死流水线）。
    """
    if enabled is None:
        fetchers = _FETCHERS
    else:
        fetchers = [f for name, f in _FETCHER_REGISTRY.items() if name in enabled]
    events: List[NewsEvent] = []
    for fetch in fetchers:
        try:
            events.extend(fetch())
        except Exception as exc:  # akshare 接口偶发不可用/改名
            logger.warning("%s 抓取失败：%s", fetch.__name__, exc)
    return events
