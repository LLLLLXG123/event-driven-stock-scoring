"""理论前提修订稿（docs/2026-10-10-评分体系理论前提修订稿.md）§2/§4/§5/§6.4 的数字复现脚本。

只读 securities.db 与 validation/m2_* ，不改任何数据。用法（项目根目录，需 numpy/pandas/scipy/pyyaml）：
    python3 -m scripts.theory_diagnostics

输出四部分：
1. 样本结构：快照式抓取的发布日分布、M2 观测的交易日簇、按交易日的 ICC 与设计效应、日内 Spearman；
2. 区分效度风险：分数与文本长度、来源格式的关系；
3. 权重敏感性：等权 / Dirichlet 随机权重 / 去一维度与现行排序的 Spearman 及前 10% Jaccard；
4. 检验力表：Fisher z 近似下 80% 检验力所需样本量。
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime

import numpy as np
import pandas as pd
import yaml
from scipy import stats

from scripts.m2_event_study import BOARD_ETF, CACHE, OBS_CSV, align_t0, match_boards

DIMS = ["entity_level", "action_strength", "event_type", "impact_scope"]


def _load_events() -> pd.DataFrame:
    con = sqlite3.connect("securities.db")
    ev = pd.read_sql("select id, title, content, source, publish_time, score, score_detail from events", con)
    ev["sd"] = ev["score_detail"].apply(lambda s: json.loads(s) if isinstance(s, str) and s else {})
    for k in DIMS:
        ev[k] = ev["sd"].apply(lambda d, k=k: (d.get(k) or {}).get("tier"))
    return ev


def _icc1(df: pd.DataFrame, y: str, g: str) -> float:
    """单因素方差分析 ICC(1)，簇大小不等时用 n0 校正。"""
    groups = [x[y].dropna().to_numpy() for _, x in df.groupby(g)]
    k, n_total = len(groups), sum(len(x) for x in groups)
    grand = np.concatenate(groups).mean()
    msb = sum(len(x) * (x.mean() - grand) ** 2 for x in groups) / (k - 1)
    msw = sum(((x - x.mean()) ** 2).sum() for x in groups) / (n_total - k)
    n0 = (n_total - sum(len(x) ** 2 for x in groups) / n_total) / (k - 1)
    return (msb - msw) / (msb + (n0 - 1) * msw)


def sample_structure(ev: pd.DataFrame) -> None:
    print("== 1. 样本结构 ==")
    print("发布日分布（快照式抓取）：", ev["publish_time"].str[:10].value_counts().sort_index().to_dict())
    obs = pd.read_csv(OBS_CSV)
    m = len(obs) / obs["t0"].nunique()
    print(f"M2 观测 n={len(obs)}，交易日簇 {obs['t0'].nunique()} 个，每簇平均 {m:.1f}")
    for y in ["abs_ar_t0", "abs_car_t3", "abn_vol"]:
        icc = _icc1(obs, y, "t0")
        deff = 1 + (m - 1) * icc
        print(f"  ICC({y}|交易日)={icc:.3f}  DEFF={deff:.2f}  有效样本≈{len(obs) / deff:.0f}")
    for y in ["abs_ar_t0", "abs_car_t3"]:
        rs = [stats.spearmanr(x["score"], x[y])[0] for _, x in obs.groupby("t0")]
        print(f"  日内 Spearman(score,{y})：{[round(float(r), 3) for r in rs]}，均值 {np.mean(rs):.3f}")

    # M2 每个 (ETF, T0) 的主导事件（组内最高分）按分数五分位看影响范围/主体构成
    idx = pd.read_csv(CACHE / "index_000300.csv", parse_dates=["日期"])
    tds = sorted(idx["日期"].dt.date)
    rows = []
    for _, r in ev.iterrows():
        t0 = align_t0(datetime.fromisoformat(r["publish_time"]), tds)
        if t0 is None:
            continue
        for b in match_boards(r["title"]):
            code = BOARD_ETF.get(b)
            if code and (CACHE / f"etf_{code}.csv").exists():
                rows.append({"etf": code, "t0": t0.isoformat(), "score": r["score"],
                             "scope": r["impact_scope"], "ent": r["entity_level"]})
    top = (pd.DataFrame(rows).sort_values("score", ascending=False)
           .groupby(["etf", "t0"]).head(1).merge(obs[["etf", "t0"]], on=["etf", "t0"]))
    top["q"] = pd.qcut(top["score"].rank(method="first"), 5, labels=["Q1", "Q2", "Q3", "Q4", "Q5"])
    print("  主导事件影响范围 × 分数五分位：")
    print(pd.crosstab(top["q"], top["scope"].fillna("未命中")).to_string())
    print("  主导事件主体层级 × 分数五分位：")
    print(pd.crosstab(top["q"], top["ent"].fillna("未命中")).to_string())


def discriminant(ev: pd.DataFrame) -> None:
    print("\n== 2. 区分效度风险 ==")
    for col, s in [("标题长度", ev["title"].str.len()), ("正文长度", ev["content"].fillna("").str.len())]:
        r, p = stats.spearmanr(ev["score"], s)
        print(f"  Spearman(分数, {col}) = {r:.3f} (p={p:.1e})")
    full_text_title = ev["title"] == ev["content"]
    print(f"  正文充当标题的条目 {full_text_title.mean():.1%}；分数均值 {ev.loc[full_text_title, 'score'].mean():.2f}"
          f" vs 其他 {ev.loc[~full_text_title, 'score'].mean():.2f}")


def weight_sensitivity(ev: pd.DataFrame) -> None:
    print("\n== 3. 权重敏感性 ==")
    with open("config/knowledge_base.yaml", encoding="utf-8") as f:
        kb = yaml.safe_load(f)
    w_cur = np.array([kb["dimensions"][d]["weight"] for d in DIMS])
    mx = {d: max(float(t["score"]) for t in kb["dimensions"][d]["tiers"]) for d in DIMS}
    x = np.array([[(sd[d]["sub_score"] / mx[d]) if d in sd else 0.0 for d in DIMS] for sd in ev["sd"]])
    s_cur = 10 * x @ w_cur
    print(f"  按证据链复算 vs 库内存储：最大差 {np.abs(s_cur - ev['score'].to_numpy()).max():.3f}")

    def jac(a, b, q=0.9):
        ta, tb = a >= np.quantile(a, q), b >= np.quantile(b, q)
        return (ta & tb).sum() / max(1, (ta | tb).sum())

    s_eq = 10 * x.mean(axis=1)
    print(f"  等权：Spearman {stats.spearmanr(s_cur, s_eq)[0]:.3f}，前10% Jaccard {jac(s_cur, s_eq):.2f}")
    rng = np.random.default_rng(20261010)
    rho, jj = [], []
    for _ in range(2000):
        s = 10 * x @ rng.dirichlet(np.ones(len(DIMS)))
        rho.append(stats.spearmanr(s_cur, s)[0])
        jj.append(jac(s_cur, s))
    print(f"  Dirichlet(1,1,1,1)×2000：Spearman 中位 {np.median(rho):.3f} / 5%分位 {np.percentile(rho, 5):.3f}；"
          f"前10% Jaccard 中位 {np.median(jj):.2f} / 5%分位 {np.percentile(jj, 5):.2f}")
    for j, d in enumerate(DIMS):
        w = w_cur.copy()
        w[j] = 0
        print(f"  去掉 {d}：Spearman {stats.spearmanr(s_cur, 10 * x @ (w / w.sum()))[0]:.3f}")
    print("  维度子分两两 Spearman：")
    print(pd.DataFrame(stats.spearmanr(x)[0], index=DIMS, columns=DIMS).round(2).to_string())


def power_table() -> None:
    print("\n== 4. 检验力（80%，双侧 α=0.05，Fisher z）==")
    z = stats.norm.ppf
    for rho in (0.24, 0.20, 0.15, 0.10):
        c = 0.5 * np.log((1 + rho) / (1 - rho))
        print(f"  ρ={rho}: n={np.ceil(((z(0.975) + z(0.8)) / c) ** 2 + 3):.0f}")


if __name__ == "__main__":
    events = _load_events()
    sample_structure(events)
    discriminant(events)
    weight_sensitivity(events)
    power_table()
