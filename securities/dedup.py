"""跨源去重：标题归一化 + 同日相似度判重。纯函数，不碰网络与数据库。

设计依据见 docs/2026-06-12-多源新闻接入-设计.md §3。
"""
import re
import unicodedata
from difflib import SequenceMatcher
from typing import Dict, List, Tuple

from securities.models import NewsEvent

# 同日事件归一化标题相似度达到该值即判重。调低更激进（可能误合不同事件），调高更保守（漏合改写稿）。
SIM_THRESHOLD = 0.75

# 标点与空白：ASCII 标点区段 + 常见中文标点（NFKC 不转换的表意标点要显式列出）
_PUNCT = re.compile(r"[\s!-/:-@\[-`{-~。，、；：？！「」『』（）《》〈〉【】〔〕“”‘’…—·～]+")


def normalize_title(title: str) -> str:
    """去标点与空格、全角转半角（NFKC）、转小写。"""
    t = unicodedata.normalize("NFKC", str(title))
    return _PUNCT.sub("", t).lower()


def is_duplicate(a: NewsEvent, b: NewsEvent) -> bool:
    """归一化标题相等 → 重复；否则仅同一发布日期时按相似度判重。"""
    na, nb = normalize_title(a.title), normalize_title(b.title)
    if na == nb:
        return True
    da, db = _publish_date_str(a), _publish_date_str(b)
    if not da or da != db:
        return False
    return SequenceMatcher(None, na, nb).ratio() >= SIM_THRESHOLD


def _publish_date_str(e: NewsEvent) -> str:
    """publish_time 的日期部分；辨认不出时返回空串（该事件只走精确匹配快路径）。"""
    s = str(e.publish_time or "")[:10]
    return s if re.match(r"\d{4}-\d{2}-\d{2}$", s) else ""
