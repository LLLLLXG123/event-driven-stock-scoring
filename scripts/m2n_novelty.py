"""§17 预注册检验：新颖度维度的 H9（市场，检验解释 1）与 H10（机制，检验解释 2）。

用法（项目根目录；先 `python3 -m scripts.compute_novelty`）：
    python3 -m scripts.m2n_novelty

H9：发布方板块代码映射的 (ETF, 交易日) 面板（T0 ≥ 2026-07-13，保证完整 5 天回看），
    S3 = 格内 max(分数 × 新颖度)，U ~ news + S3 + log(1+事件数) + ETF FE + 日期 FE，按日期聚类。
H9b：赛马（同时放原分数）；H9c：以 S3 的 99% 分位做 clean-window（只报告）。
H10：窗口语料（发布时间 [07-07 15:00, 10-10)）中有动作强度命中的事件，
     Spearman(动作强度子分, 新颖度) < 0 且 p < 0.05。H10b 与预期标记只做描述。
"""

from __future__ import annotations

import sqlite3
from datetime import date

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import stats

from scripts import m2prime_event_study as m2p
from securities.novelty import expectation_markers

H9_START = date(2026, 7, 13)
REF_START, REF_END = "2026-07-07 15:00:00", "2026-10-10 00:00:00"
MAJOR = 6.05
CLEAN, MIN_HIGH = 5, 30


def _novelty_map() -> pd.Series:
    con = sqlite3.connect("securities.db")
    s = pd.read_sql("select id, novelty from events", con).set_index("id")["novelty"]
    con.close()
    return s


def h9(prices, ev, days, last) -> None:
    print("\n[H9] 判据：S3 系数 > 0 且按日期聚类 p < 0.05（检验解释 1：缺意外项）")
    e = ev[(ev["t0"] >= H9_START) & (ev["t0"] <= last)].copy()
    e["s3"] = e["score"] * e["novelty"]
    rows = [{"etf": c, "d": r["t0"], "score": r["score"], "s3": r["s3"]}
            for _, r in e.iterrows() for c in m2p._bk_etfs(r)]
    m = pd.DataFrame(rows)
    cell = m.groupby(["etf", "d"]).agg(S3=("s3", "max"), score=("score", "max"),
                                       n_events=("s3", "size")).reset_index()
    p = prices[(prices["d"] >= H9_START) & (prices["d"] <= last)].dropna(subset=["U", "sigma"])
    p = p.merge(cell, on=["etf", "d"], how="left")
    p["news"] = p["S3"].notna().astype(int)
    p[["S3", "score", "n_events"]] = p[["S3", "score", "n_events"]].fillna(0.0)
    p["dstr"] = p["d"].astype(str)
    g = p["dstr"].astype("category").cat.codes
    print(f"  面板 {len(p)} 个 (ETF, 日)，交易日 {p['dstr'].nunique()} 个，有映射新闻 {p['news'].mean():.1%}")
    f = smf.ols("U ~ news + S3 + np.log1p(n_events) + C(etf) + C(dstr)", data=p).fit(
        cov_type="cluster", cov_kwds={"groups": g})
    ok = f.params["S3"] > 0 and f.pvalues["S3"] < 0.05
    print(f"  S3 β = {f.params['S3']:+.4f}（p = {f.pvalues['S3']:.3f}），news β = {f.params['news']:+.3f}"
          f"（p = {f.pvalues['news']:.3f}）→ H9 {'通过（待复制）' if ok else '未通过'}")
    f2 = smf.ols("U ~ news + S3 + score + np.log1p(n_events) + C(etf) + C(dstr)", data=p).fit(
        cov_type="cluster", cov_kwds={"groups": g})
    print(f"  [H9b 赛马·只报告] S3 β = {f2.params['S3']:+.4f}（p = {f2.pvalues['S3']:.3f}），"
          f"原分数 β = {f2.params['score']:+.4f}（p = {f2.pvalues['score']:.3f}）")
    nz = p[p["news"] == 1].copy()
    nz["q"] = pd.qcut(nz["S3"].rank(method="first"), 5, labels=["Q1", "Q2", "Q3", "Q4", "Q5"])
    print("  [只报告] S3 五档 U 均值：", nz.groupby("q", observed=True)["U"].mean().round(3).to_dict(),
          "| 无新闻：", round(p.loc[p["news"] == 0, "U"].mean(), 3))

    # H9c：clean-window（以 S3 的事件级 99% 分位为高分线）
    thr = e["s3"].quantile(0.99)
    pos = {d: i for i, d in enumerate(days)}
    cell["i"] = cell["d"].map(pos)
    med = cell["S3"].median()
    out = []
    for etf, gg in cell.groupby("etf"):
        hi = sorted(gg.loc[gg["S3"] >= thr, "i"])
        for _, r in gg.iterrows():
            if r["S3"] >= thr and not [j for j in hi if j != r["i"] and abs(j - r["i"]) <= CLEAN]:
                out.append({"etf": etf, "d": r["d"], "High": 1})
            elif r["S3"] <= med and all(abs(j - r["i"]) > CLEAN for j in hi):
                out.append({"etf": etf, "d": r["d"], "High": 0})
    s = pd.DataFrame(out).merge(prices, on=["etf", "d"]).dropna(subset=["U"])
    n_hi = int(s["High"].sum())
    desc = s.groupby("High")["U"].agg(["count", "mean", "median"]).round(3).to_dict("index")
    print(f"  [H9c·只报告] S3 高分线 {thr:.2f}；孤立高分格 {n_hi} 个；U：{desc}")
    if n_hi >= MIN_HIGH:
        gs = s["d"].astype(str).astype("category").cat.codes
        fc = smf.ols("U ~ High + C(etf)", data=s).fit(cov_type="cluster", cov_kwds={"groups": gs})
        print(f"    β_High = {fc.params['High']:+.3f}（p = {fc.pvalues['High']:.3f}）")
    else:
        print(f"    孤立高分格 < {MIN_HIGH}，只报告描述统计")


def h10(ev_all: pd.DataFrame) -> None:
    print("\n[H10] 判据：Spearman(动作强度子分, 新颖度) < 0 且 p < 0.05（检验解释 2：正式动作多为旧信息）")
    pt = ev_all["publish_time"].astype(str).str.replace("T", " ")
    w = ev_all[(pt >= REF_START) & (pt < REF_END)].copy()
    w["act"] = w["sd"].apply(lambda d: (d.get("action_strength") or {}).get("sub_score"))
    a = w[w["act"].notna()]
    rho, p = stats.spearmanr(a["act"], a["novelty"])
    ok = rho < 0 and p < 0.05
    print(f"  n = {len(a)}：ρ = {rho:+.3f}（p = {p:.1e}）→ H10 {'通过' if ok else '未通过'}")
    print("\n[H10b 描述] 各档新颖度均值（括号内为条数）：")
    for dim in ["action_strength", "entity_level", "event_type"]:
        t = w["sd"].apply(lambda d, k=dim: (d.get(k) or {}).get("tier")).fillna("未命中")
        tab = w.groupby(t)["novelty"].agg(["mean", "count"])
        print(f"  {dim}: " + "；".join(f"{k} {v['mean']:.3f}({int(v['count'])})"
                                       for k, v in tab.sort_values("mean").iterrows()))
    major = w[w["score"] >= MAJOR]
    print(f"  \"重大\"档 {len(major)} 条，其中新颖度 < 0.5 占 {(major['novelty'] < 0.5).mean():.1%}"
          f"（全窗口 {(w['novelty'] < 0.5).mean():.1%}）")
    mk = w.apply(lambda r: expectation_markers(f"{r['title']} {r['content']}"), axis=1)
    for k in ["超预期", "符合预期", "征求意见"]:
        has = mk.apply(lambda s, k=k: k in s)
        print(f"  预期标记「{k}」：全窗口 {has.mean():.1%}，\"重大\"档 {has[w['score'] >= MAJOR].mean():.1%}")


if __name__ == "__main__":
    prices, _, days = m2p.load_prices()
    nov = _novelty_map()
    con = sqlite3.connect("securities.db")
    ev_all = pd.read_sql("select id, title, content, publish_time, score, score_detail from events", con)
    con.close()
    import json
    ev_all["sd"] = ev_all["score_detail"].apply(lambda s: json.loads(s) if isinstance(s, str) and s else {})
    ev_all["novelty"] = ev_all["id"].map(nov)
    ev = m2p.load_events(days)
    ev["novelty"] = ev["id"].map(nov)
    last = days[days.index(max(d for d in days if d <= ev["t0"].max())) - 2]
    h10(ev_all)
    h9(prices, ev, days, last)
