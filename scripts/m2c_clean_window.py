"""M2c：孤立高分事件的 clean-window 事件研究（预注册见 docs/2026-10-10-评分体系理论前提修订稿.md §13）。

用法（项目根目录）：
    python3 -m scripts.m2c_clean_window                 # 主分析：东财发布方板块代码映射
    python3 -m scripts.m2c_clean_window --mapping lex   # 稳健性：标题词典映射（不作判据）
"""

from __future__ import annotations

import sys

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import stats

from scripts import m2prime_event_study as m2p

CLEAN = 5          # 前后各 5 个交易日内无其他高分格
Q_HIGH = 0.99      # 高分阈值：窗口内事件分数 99% 分位
MIN_HIGH = 30      # 孤立高分格少于此数 → 检验力不足、无结论


def cells(ev: pd.DataFrame, mapper) -> pd.DataFrame:
    rows = [{"etf": c, "d": r["t0"], "score": r["score"], "title": r["title"]}
            for _, r in ev.iterrows() for c in mapper(r)]
    m = pd.DataFrame(rows)
    return m.sort_values("score", ascending=False).groupby(["etf", "d"]).head(1)


def main(mapper, label: str) -> None:
    prices, _, days = m2p.load_prices()
    ev = m2p.load_events(days)
    last = days[days.index(max(d for d in days if d <= ev["t0"].max())) - 2]
    ev = ev[ev["t0"] <= last]
    thr = ev["score"].quantile(Q_HIGH)
    c = cells(ev, mapper)
    pos = {d: i for i, d in enumerate(days)}
    c["i"] = c["d"].map(pos)
    med = c["score"].median()
    print(f"[{label}] 事件 {len(ev)} 条；高分阈值（99% 分位）= {thr:.2f}；有新闻格 {len(c)} 个，格最高分中位数 = {med:.2f}")

    out = []
    for etf, g in c.groupby("etf"):
        hi_idx = sorted(g.loc[g["score"] >= thr, "i"])
        for _, r in g.iterrows():
            near = [j for j in hi_idx if j != r["i"] and abs(j - r["i"]) <= CLEAN]
            if r["score"] >= thr and not near:
                out.append({**r, "High": 1})
            elif r["score"] <= med and all(abs(j - r["i"]) > CLEAN for j in hi_idx):
                out.append({**r, "High": 0})
    s = pd.DataFrame(out).merge(prices, on=["etf", "d"]).dropna(subset=["U", "scar"])
    s["dstr"] = s["d"].astype(str)
    n_hi, n_lo = int(s["High"].sum()), int((s["High"] == 0).sum())
    print(f"孤立高分格 {n_hi} 个（ETF {s.loc[s.High == 1, 'etf'].nunique()} 只），对照格 {n_lo} 个")
    print(s.groupby("High")[["U", "scar"]].agg(["mean", "median"]).round(3).to_string())
    if n_hi < MIN_HIGH:
        print(f"→ 孤立高分格 < {MIN_HIGH}：检验力不足，H8 记为无结论")
        return
    g = s["dstr"].astype("category").cat.codes
    for y, tag in [("U", "H8（主判据）"), ("scar", "H8b（次要）")]:
        f = smf.ols(f"{y} ~ High + C(etf)", data=s).fit(cov_type="cluster", cov_kwds={"groups": g})
        verdict = ""
        if y == "U":
            verdict = " → H8 " + ("通过（待新窗口复制）" if f.params["High"] > 0 and f.pvalues["High"] < 0.05 else "未通过")
        print(f"{tag}: β_High = {f.params['High']:+.3f}（日期聚类 p = {f.pvalues['High']:.3f}）{verdict}")
    h = s[s["High"] == 1]
    rho, p = stats.spearmanr(h["score"], h["U"])
    print(f"H8c（次要）：孤立高分格内 Spearman(score, U) = {rho:+.3f}（p = {p:.3f}，n = {len(h)}）")
    print("孤立高分格中 U 最大的 5 个：")
    print(h.sort_values("U", ascending=False).head(5)[["etf", "dstr", "score", "U", "title"]]
          .assign(title=lambda x: x["title"].str[:40]).to_string(index=False))


if __name__ == "__main__":
    if "--mapping" in sys.argv and sys.argv[sys.argv.index("--mapping") + 1] == "lex":
        main(m2p._lexicon_etfs, "稳健性：标题词典映射")
    else:
        main(m2p._bk_etfs, "主分析：发布方板块代码映射")
