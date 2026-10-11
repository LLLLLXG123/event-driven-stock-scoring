"""新颖度（陈旧信息度量）：一条新闻与它之前 5 天内库内新闻的最大文本相似度的补数。

定义见 docs/2026-10-10-评分体系理论前提修订稿.md §17（预注册、实现前冻结）：
- 文本：标题与正文前 120 字分别归一（同 dedup.normalize_title）后取字符二元组，合并为集合（只记有无）；
- 权重：参照语料上冻结的 IDF，idf(b) = ln((N+1)/(df+1)) + 1，未见二元组取 ln(N+1) + 1；
- 相似度：IDF 加权、L2 归一化的二元向量余弦；回看 [t − 5 天, t)，严格早于本条；
- 新颖度 = 1 − 最大余弦；回看为空或本条文本为空时取 1。
借鉴 Tetlock (2011) 用文本相似度度量陈旧信息的思路。

novelty_reference 是**规范定义**（纯 Python）；batch_novelty 用 scipy 稀疏矩阵加速，
单测保证二者逐条一致。scipy 在函数内导入（项目惯例：无此依赖也能导入本模块）。
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from securities.dedup import normalize_title

CONTENT_CHARS = 120
WINDOW_DAYS = 5

# 文本预期标记（本轮只做描述统计，见 §17）
_MARKERS = {
    "超预期": ("超预期", "超出预期", "好于预期", "意外", "首次", "首个", "首批", "罕见", "突发"),
    "符合预期": ("符合预期", "如期", "重申", "再次", "延续"),
    "征求意见": ("征求意见", "草案"),
}


def _bigrams(text: str) -> Set[str]:
    t = normalize_title(text or "")
    return {t[i:i + 2] for i in range(len(t) - 1)}


def bigram_set(title: Optional[str], content: Optional[str]) -> Set[str]:
    """标题与正文前 120 字分别归一取二元组后取并集（分开取，避免拼接处产生假二元组）。"""
    return _bigrams(title or "") | _bigrams((content or "")[:CONTENT_CHARS])


def build_idf(docs: Iterable[Set[str]]) -> Tuple[Dict[str, float], float]:
    """参照语料 → (idf 表, 未见二元组的 idf)。"""
    df: Dict[str, int] = {}
    n = 0
    for d in docs:
        n += 1
        for b in d:
            df[b] = df.get(b, 0) + 1
    idf = {b: math.log((n + 1) / (c + 1)) + 1 for b, c in df.items()}
    return idf, math.log(n + 1) + 1


def _cos(a: Set[str], b: Set[str], w: Callable[[str], float]) -> float:
    na = math.sqrt(sum(w(x) ** 2 for x in a))
    nb = math.sqrt(sum(w(x) ** 2 for x in b))
    if na == 0 or nb == 0:
        return 0.0
    return sum(w(x) ** 2 for x in a & b) / (na * nb)


def novelty_reference(target: Set[str], prior: Sequence[Set[str]],
                      w: Callable[[str], float]) -> float:
    """规范定义：1 − max 余弦。无回看对象或本条文本为空 → 1.0。"""
    if not target or not prior:
        return 1.0
    return 1.0 - max(_cos(target, p, w) for p in prior)


def _parse(t: str) -> Optional[datetime]:
    try:
        return datetime.fromisoformat(str(t).strip())
    except ValueError:
        return None


def batch_novelty(items: Sequence[Tuple[int, str, Set[str]]], idf: Dict[str, float],
                  unseen: float, window_days: int = WINDOW_DAYS,
                  chunk: int = 1000) -> Dict[int, Optional[float]]:
    """批量计算 {id: 新颖度}。items = [(id, publish_time, 二元组集合)]；时间解析失败的记 None。

    按时间排序后分块：每块与"块内最早时刻 − window_days"之后的行做稀疏矩阵乘法，
    再按"严格更早且在窗口内"掩码取最大余弦。
    """
    import numpy as np
    from scipy import sparse

    out: Dict[int, Optional[float]] = {}
    rows = []
    for i, t, s in items:
        dt = _parse(t)
        if dt is None:
            out[i] = None
        else:
            rows.append((dt, i, s))
    if not rows:
        return out
    rows.sort(key=lambda r: r[0])
    vocab: Dict[str, int] = {}
    indptr, indices, data = [0], [], []
    for _, _, s in rows:
        ws = []
        for b in s:
            j = vocab.setdefault(b, len(vocab))
            ws.append((j, idf.get(b, unseen)))
        norm = math.sqrt(sum(v * v for _, v in ws)) or 1.0
        for j, v in ws:
            indices.append(j)
            data.append(v / norm)
        indptr.append(len(indices))
    x = sparse.csr_matrix((data, indices, indptr), shape=(len(rows), max(1, len(vocab))))
    ts = np.array([r[0].timestamp() for r in rows])
    empty = np.array([len(r[2]) == 0 for r in rows])
    win = window_days * 86400.0
    for a in range(0, len(rows), chunk):
        b = min(a + chunk, len(rows))
        w0 = int(np.searchsorted(ts, ts[a] - win, side="left"))
        sim = (x[a:b] @ x[w0:b].T).toarray()
        ti, tj = ts[a:b][:, None], ts[w0:b][None, :]
        mask = (tj < ti) & (tj >= ti - win)
        sim = np.where(mask, sim, -np.inf)
        best = sim.max(axis=1)
        for k in range(b - a):
            r = a + k
            if empty[r] or not np.isfinite(best[k]):
                out[rows[r][1]] = 1.0
            else:
                out[rows[r][1]] = float(1.0 - max(0.0, best[k]))
    return out


def nearest_prior(title: Optional[str], content: Optional[str], publish_time: str,
                  candidates: Iterable[Tuple[Optional[str], Optional[str], str, object]],
                  w: Callable[[str], float],
                  window_days: int = WINDOW_DAYS) -> Tuple[Optional[float], object]:
    """单条事件的新颖度及最相似前文（界面详情用，口径同 novelty_reference）。

    candidates = [(标题, 正文, 发布时间, payload)]，函数自行筛出 [t − window_days, t) 内的。
    返回 (新颖度, 最相似前文的 payload)；无前文 → (1.0, None)；本条时间无法解析 → (None, None)。
    """
    t = _parse(publish_time)
    if t is None:
        return None, None
    lo = t - timedelta(days=window_days)
    target = bigram_set(title, content)
    best_sim, best = -1.0, None
    for ct, cc, cpt, payload in candidates:
        tc = _parse(cpt)
        if tc is None or not lo <= tc < t:
            continue
        sim = _cos(target, bigram_set(ct, cc), w)
        if sim > best_sim:
            best_sim, best = sim, payload
    if best is None or not target:
        return 1.0, None
    return 1.0 - max(0.0, best_sim), best


def expectation_markers(text: Optional[str]) -> Set[str]:
    """文本里出现的预期类标记（描述统计用）。"""
    t = text or ""
    return {k for k, words in _MARKERS.items() if any(w in t for w in words)}
