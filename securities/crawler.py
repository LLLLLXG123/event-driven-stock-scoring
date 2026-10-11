import logging
from datetime import datetime, timedelta, timezone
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


# ── 东方财富 7×24 快讯：直连接口（与 akshare.stock_info_global_em 同一接口），
#    以便保留发布方标注的关联证券/板块代码 stockList，并支持按游标回溯历史（回填用）。
EM_FASTNEWS_URL = "https://np-weblist.eastmoney.com/comm/web/getFastNewsList"
_CST = timezone(timedelta(hours=8))


def em_cursor_for(dt: str) -> int:
    """北京时间 "YYYY-MM-DD HH:MM:SS" → 东财翻页游标（≈ Unix 秒 × 10^6）。
    以此作 sortEnd 可直接返回该时刻之前的快讯。"""
    t = datetime.strptime(dt, "%Y-%m-%d %H:%M:%S").replace(tzinfo=_CST)
    return int(t.timestamp()) * 10**6


def em_fetch_page(sort_end: str = "", page_size: int = 200, session=None):
    """取一页快讯，返回 (条目列表, 下一页游标)。sort_end 为空取最新一页。跑时才碰网络。"""
    import time as _time
    import requests
    sess = session or requests.Session()
    r = sess.get(EM_FASTNEWS_URL, timeout=15, params={
        "client": "web", "biz": "web_724", "fastColumn": "102",
        "sortEnd": str(sort_end), "pageSize": str(page_size),
        "req_trace": str(int(_time.time() * 1000)),
    })
    r.raise_for_status()
    data = r.json().get("data") or {}
    return data.get("fastNewsList") or [], data.get("sortEnd")


def em_items_to_events(items: List[Dict[str, Any]], now: Optional[str] = None) -> List[NewsEvent]:
    """东财快讯条目 → NewsEvent。字段映射与 akshare 版一致（标题/摘要/发布时间/文章链接），
    另存 stockList 为 related_codes（空列表归一为 None）。无标题的丢弃。"""
    if now is None:
        now = datetime.now().isoformat(timespec="seconds")
    events: List[NewsEvent] = []
    for it in items:
        title = str(it.get("title") or "").strip()
        if not title:
            continue
        codes = [str(c) for c in (it.get("stockList") or []) if c]
        events.append(NewsEvent(
            title=title,
            content=str(it.get("summary") or "").strip(),
            source="东方财富",
            url=f"https://finance.eastmoney.com/a/{it.get('code')}.html",
            publish_time=str(it.get("showTime") or "").strip(),
            fetched_at=now,
            related_codes=codes or None,
        ))
    return events


def em_collect_since(since: str, fetch_page, pace: float = 1.5,
                     max_pages: int = 400) -> List[Dict[str, Any]]:
    """从最新一页按游标往回翻，直到本页最早一条不晚于 since，返回晚于 since 的条目。

    fetch_page(cursor) -> (条目列表, 下一页游标)，可注入假对象便于单测。用于每日增量补抓：
    电脑某几天没开机也能一次补齐空窗。异常不在此重试，向上抛给调用方（不重试风暴）。
    """
    import time as _time
    out: List[Dict[str, Any]] = []
    cursor = ""
    for _ in range(max_pages):
        items, nxt = fetch_page(cursor)
        if not items:
            break
        out.extend(it for it in items if str(it.get("showTime")) > since)
        if min(str(it.get("showTime")) for it in items) <= since or not nxt:
            break
        cursor = nxt
        if pace:
            _time.sleep(pace)
    return out


def fetch_eastmoney() -> List[NewsEvent]:
    """抓东方财富全球财经快讯最新一页（200 条）。跑时才碰网络，单测不调用本函数。"""
    items, _ = em_fetch_page()
    return em_items_to_events(items)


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
