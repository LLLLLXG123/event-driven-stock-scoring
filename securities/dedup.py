"""跨源去重：标题归一化 + 同日相似度判重。纯函数，不碰网络与数据库。

设计依据见 docs/2026-06-12-多源新闻接入-设计.md §3。
"""
import re
import unicodedata
from difflib import SequenceMatcher
from typing import Dict, List, Optional, Tuple

from securities.models import NewsEvent

# 同日相似度判重的回退默认值；运行时由 config.thresholds.sim_threshold 提供
# （见 config/scoring.yaml），此常量仅在未显式传入时兜底。
SIM_THRESHOLD = 0.75

# 标点与空白：ASCII 标点区段 + 常见中文标点（NFKC 不转换的表意标点要显式列出）
_PUNCT = re.compile(r"[\s!-/:-@\[-`{-~。，、；：？！「」『』（）《》〈〉【】〔〕“”‘’…—·～]+")


def normalize_title(title: str) -> str:
    """去标点与空格、NFKC 归一（全角转半角、兼容分解如 ①→1）、转小写。"""
    t = unicodedata.normalize("NFKC", str(title))
    return _PUNCT.sub("", t).lower()


def is_duplicate(a: NewsEvent, b: NewsEvent,
                 sim_threshold: float = SIM_THRESHOLD) -> bool:
    """归一化标题相等 → 重复；否则仅同一发布日期时按相似度判重。
    sim_threshold 默认取模块常量，运行时由 config 注入。"""
    na, nb = normalize_title(a.title), normalize_title(b.title)
    if na == nb:
        return True
    da, db = _publish_date_str(a), _publish_date_str(b)
    if not da or da != db:
        return False
    return SequenceMatcher(None, na, nb).ratio() >= sim_threshold


def _publish_date_str(e: NewsEvent) -> str:
    """publish_time 的日期部分；辨认不出时返回空串（该事件只走精确匹配快路径）。"""
    s = str(e.publish_time or "")[:10]
    return s if re.match(r"\d{4}-\d{2}-\d{2}$", s) else ""


def merge_source(base: Optional[str], extra: Optional[str]) -> str:
    """源名合并："东方财富" + "财联社" → "东方财富/财联社"，已含的不重复追加。"""
    parts = [p for p in str(base or "").split("/") if p]
    for p in str(extra or "").split("/"):
        if p and p not in parts:
            parts.append(p)
    return "/".join(parts)


def _pt_key(e: NewsEvent) -> str:
    # 空 publish_time（None 或空串）视为最晚，避免脏数据抢占"最早发布"
    s = str(e.publish_time or "")
    return s if s else "9999"


def dedup_events(new_events: List[NewsEvent], existing: List[NewsEvent],
                 sim_threshold: float = SIM_THRESHOLD,
                 ) -> Tuple[List[NewsEvent], List[Tuple[int, str]]]:
    """新批次内部去重 + 与库内事件查重。

    返回 (去重后的新事件, 库内事件需补写的 (event_id, 合并后source) 列表)。
    重复组内保留 publish_time 最早者；与库内重复时一律保留库内条目
    （库内可能已挂 AI 解析，替换会孤儿化），只把新源名合并回去。

    注意：会原地修改入参对象的 source 字段（新批次保留条目与 existing 命中条目），
    调用方不应在调用后继续把 existing 当作"库内原值"使用；updates 列表才是权威输出。
    """
    kept: List[NewsEvent] = []
    for e in new_events:
        dup = next((k for k in kept if is_duplicate(e, k, sim_threshold)), None)
        if dup is None:
            kept.append(e)
        elif _pt_key(e) < _pt_key(dup):
            e.source = merge_source(e.source, dup.source)
            kept[kept.index(dup)] = e
        else:
            dup.source = merge_source(dup.source, e.source)

    remaining: List[NewsEvent] = []
    updates: Dict[int, str] = {}
    for e in kept:
        hit = next((x for x in existing if is_duplicate(e, x, sim_threshold)), None)
        if hit is None:
            remaining.append(e)
            continue
        merged = merge_source(hit.source, e.source)
        if merged != hit.source:
            assert hit.id is not None   # existing 来自库，必有 id
            hit.source = merged   # 同批次多条命中同一库内事件时在此基础上继续合并
            updates[hit.id] = merged
    return remaining, list(updates.items())
