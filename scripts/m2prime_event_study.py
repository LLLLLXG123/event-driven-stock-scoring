"""M2′：按理论修订稿（docs/2026-10-10-评分体系理论前提修订稿.md §6）预注册设计的事件研究。

用法（项目根目录；先 `python3 -m scripts.backfill_eastmoney` 补齐连续新闻、
`python3 scripts/m2_event_study.py fetch --refresh` 重拉行情）：
    python3 -m scripts.m2prime_event_study               # M2′：标题词典映射
    python3 -m scripts.m2prime_event_study --mapping bk  # M2″：东财发布方板块代码映射（修订稿 §11）

与 M2 一期的区别（对应修订稿 D2–D5、H2/H3/H6/H7）：
- 样本：2026-07-08 起**连续**新闻窗口内的 (ETF, 交易日) 全面板，含无新闻日（D4）；
- 效标：Beaver U = (AR/σ)²，σ 取 T0 前第 −60~−11 个交易日 AR 的标准差（D3）；
  次效标 |SCAR(0,+2)| 与 log 异常成交；
- 推断：ETF 与日期双向固定效应，按交易日聚类稳健标准误（D5）；
- 市场层（H3，D2）：沪深300 标准化 |收益| 对当日最高"全市场宏观"事件分的日度回归（Newey-West）；
- H7：加入主导事件文本长度控制；H6：时间切分的榜首命中率比较（只报告，按预注册规则判定）。
判据写死在 CRITERIA 里，结果按判据如实输出，不事后调整。
"""

from __future__ import annotations

import csv
import json
import sqlite3
import sys
from datetime import date, datetime

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
import yaml
from scipy import stats

from scripts.m2_event_study import BOARD_ETF, CACHE, align_t0, match_boards

WINDOW_START = date(2026, 7, 8)       # 连续抓取（东财回填）覆盖的首个交易日
EST_LO, EST_HI = 60, 11               # σ 估计窗：T0 前第 60 ~ 第 11 个交易日
DIMS = ["entity_level", "action_strength", "event_type", "impact_scope"]
CRITERIA = {
    "H2": "双向固定效应下 Score 系数 > 0 且按日期聚类 p < 0.05；分数五档 U 均值大体单调（至多一处 ≤10% 回落）",
    "H3": "日度回归宏观分系数 > 0 且 HAC p < 0.05",
    "H7": "加入文本长度控制后 Score 系数仍 > 0 且 p < 0.05",
    "H6": "估计权重的样本外榜首命中率显著高于等权（bootstrap 95% CI 不含 0）才替换权重",
}


# ---------------------------------------------------------------- 映射
def _lexicon_etfs(r) -> list:
    return [BOARD_ETF[b] for b in match_boards(r["title"]) if b in BOARD_ETF]


def _load_bk_map() -> dict:
    with open("validation/m2pp_bk_etf.csv", encoding="utf-8-sig") as f:
        return {row["bk_code"]: row["etf"] for row in csv.DictReader(f)}


_BK = None


def _bk_etfs(r) -> list:
    """发布方标注的 90.BK 板块代码 → ETF（映射表运行前冻结，见修订稿 §11）。"""
    global _BK
    if _BK is None:
        _BK = _load_bk_map()
    codes = json.loads(r["related_codes"]) if isinstance(r["related_codes"], str) else []
    return sorted({_BK[c] for c in codes if c in _BK})


MAPPER = _lexicon_etfs


# ---------------------------------------------------------------- 数据
def load_prices():
    idx = pd.read_csv(CACHE / "index_000300.csv", parse_dates=["日期"])
    idx["d"] = idx["日期"].dt.date
    idx = idx.set_index("d").sort_index()
    idx["ret"] = idx["收盘"].pct_change()
    days = list(idx.index)
    panel = []
    for code in sorted(set(BOARD_ETF.values())):
        f = CACHE / f"etf_{code}.csv"
        if not f.exists():
            continue
        df = pd.read_csv(f, parse_dates=["日期"])
        df["d"] = df["日期"].dt.date
        df = df.set_index("d").sort_index().reindex(days)
        df["ret"] = df["收盘"].pct_change()
        df["ar"] = df["ret"] - idx["ret"]
        # σ_t = AR 在 [t-60, t-11] 的标准差（只用事前信息）
        df["sigma"] = df["ar"].shift(EST_HI).rolling(EST_LO - EST_HI + 1, min_periods=40).std()
        df["car3"] = df["ar"] + df["ar"].shift(-1) + df["ar"].shift(-2)
        df["vol_base"] = df["成交量"].shift(1).rolling(20).mean()
        df["etf"] = code
        panel.append(df[["etf", "ar", "sigma", "car3", "成交量", "vol_base"]].reset_index())
    p = pd.concat(panel, ignore_index=True)
    p["U"] = (p["ar"] / p["sigma"]) ** 2
    p["scar"] = (p["car3"] / (p["sigma"] * np.sqrt(3))).abs()
    p["logvol"] = np.log(p["成交量"] / p["vol_base"])
    idx["sigma"] = idx["ret"].shift(EST_HI).rolling(EST_LO - EST_HI + 1, min_periods=40).std()
    idx["z"] = (idx["ret"] / idx["sigma"]).abs()
    return p, idx, days


def load_events(days):
    con = sqlite3.connect("securities.db")
    ev = pd.read_sql("select id, title, content, publish_time, score, score_detail, related_codes from events", con)
    ev["sd"] = ev["score_detail"].apply(lambda s: json.loads(s) if isinstance(s, str) and s else {})
    for k in DIMS:
        ev[k] = ev["sd"].apply(lambda d, k=k: (d.get(k) or {}).get("tier"))
    ev["t0"] = [align_t0(datetime.fromisoformat(p), days) for p in ev["publish_time"]]
    ev = ev[ev["t0"].notna() & (ev["t0"] >= WINDOW_START)].copy()
    ev["clen"] = ev["content"].fillna("").str.len()
    return ev


# ---------------------------------------------------------------- 检验
def h2_h7(p: pd.DataFrame, ev: pd.DataFrame, last_day) -> pd.DataFrame:
    rows = []
    for _, r in ev.iterrows():
        for code in MAPPER(r):
            rows.append({"etf": code, "d": r["t0"], "score": r["score"], "clen": r["clen"], "id": r["id"]})
    m = pd.DataFrame(rows)
    top = m.sort_values("score", ascending=False).groupby(["etf", "d"]).head(1)
    cnt = m.groupby(["etf", "d"]).size().rename("n_events").reset_index()
    panel = p[(p["d"] >= WINDOW_START) & (p["d"] <= last_day)].dropna(subset=["U", "sigma"])
    panel = panel.merge(top[["etf", "d", "score", "clen"]], on=["etf", "d"], how="left") \
                 .merge(cnt, on=["etf", "d"], how="left")
    panel["news"] = panel["score"].notna().astype(int)
    panel["score"] = panel["score"].fillna(0.0)
    panel["n_events"] = panel["n_events"].fillna(0)
    panel["loglen"] = np.log1p(panel["clen"].fillna(0))
    panel["dstr"] = panel["d"].astype(str)
    g = panel["dstr"].astype("category").cat.codes

    print(f"\n面板：{len(panel)} 个 (ETF, 交易日)，ETF {panel['etf'].nunique()} 只，交易日 {panel['dstr'].nunique()} 个，"
          f"有映射新闻 {panel['news'].sum()} 个（{panel['news'].mean():.1%}）")
    print(f"\n[H2] 判据：{CRITERIA['H2']}")
    res = {}
    for y in ["U", "scar", "logvol"]:
        d = panel.dropna(subset=[y])
        fit = smf.ols(f"{y} ~ news + score + np.log1p(n_events) + C(etf) + C(dstr)", data=d).fit(
            cov_type="cluster", cov_kwds={"groups": d["dstr"].astype("category").cat.codes})
        res[y] = fit
        print(f"  {y:7s}: news β={fit.params['news']:+.3f} (p={fit.pvalues['news']:.3f})  "
              f"score β={fit.params['score']:+.4f} (p={fit.pvalues['score']:.3f})  n={int(fit.nobs)}")
    # 分档均值：无新闻组 + 有新闻五档
    nz = panel[panel["news"] == 1].copy()
    nz["q"] = pd.qcut(nz["score"].rank(method="first"), 5, labels=["Q1", "Q2", "Q3", "Q4", "Q5"])
    tab = pd.concat([panel[panel["news"] == 0].assign(q="无新闻"), nz])
    means = tab.groupby("q", observed=True)["U"].agg(["count", "mean", "median"])
    print("  U 分组（均值/中位数）：")
    print(means.round(3).to_string())
    qm = means.loc[["Q1", "Q2", "Q3", "Q4", "Q5"], "mean"].to_numpy()
    drops = [(qm[i] - qm[i + 1]) / qm[i] for i in range(4) if qm[i + 1] < qm[i]]
    mono_ok = len(drops) == 0 or (len(drops) == 1 and drops[0] <= 0.10)
    f = res["U"]
    h2 = f.params["score"] > 0 and f.pvalues["score"] < 0.05 and mono_ok
    print(f"  → H2 {'通过' if h2 else '未通过'}（score β>0 且 p<0.05：{f.params['score'] > 0 and f.pvalues['score'] < 0.05}；"
          f"五档单调条件：{mono_ok}，回落处 {[round(x, 3) for x in drops]}）")

    print(f"\n[H7] 判据：{CRITERIA['H7']}")
    d = panel.copy()
    fit7 = smf.ols("U ~ news + score + loglen + np.log1p(n_events) + C(etf) + C(dstr)", data=d).fit(
        cov_type="cluster", cov_kwds={"groups": d["dstr"].astype("category").cat.codes})
    h7 = fit7.params["score"] > 0 and fit7.pvalues["score"] < 0.05
    print(f"  score β={fit7.params['score']:+.4f} (p={fit7.pvalues['score']:.3f})，loglen β={fit7.params['loglen']:+.4f} "
          f"(p={fit7.pvalues['loglen']:.3f}) → H7 {'通过' if h7 else '未通过'}")

    # 稳健性（非判据）：日内 Spearman
    rs = [stats.spearmanr(x["score"], x["U"])[0] for _, x in nz.groupby("dstr") if len(x) >= 5]
    print(f"  [稳健性·非判据] 有新闻观测的日内 Spearman(score, U)：均值 {np.nanmean(rs):+.3f}，"
          f"正值天数 {sum(r > 0 for r in rs)}/{len(rs)}")
    return panel


def h3(idx: pd.DataFrame, ev: pd.DataFrame, last_day) -> None:
    print(f"\n[H3] 判据：{CRITERIA['H3']}")
    macro = ev[ev["impact_scope"] == "全市场宏观"].groupby("t0")["score"].max()
    d = idx[(idx.index >= WINDOW_START) & (idx.index <= last_day)][["z"]].dropna().copy()
    d["macro"] = macro.reindex(d.index).fillna(0.0)
    fit = smf.ols("z ~ macro", data=d).fit(cov_type="HAC", cov_kwds={"maxlags": 5})
    ok = fit.params["macro"] > 0 and fit.pvalues["macro"] < 0.05
    print(f"  交易日 {len(d)} 个：macro β={fit.params['macro']:+.4f} (HAC p={fit.pvalues['macro']:.3f})，"
          f"Spearman={stats.spearmanr(d['macro'], d['z'])[0]:+.3f} → H3 {'通过' if ok else '未通过'}")


def h6(panel: pd.DataFrame, ev: pd.DataFrame) -> None:
    print(f"\n[H6] 判据：{CRITERIA['H6']}")
    with open("config/knowledge_base.yaml", encoding="utf-8") as f:
        kb = yaml.safe_load(f)
    mx = {k: max(float(t["score"]) for t in kb["dimensions"][k]["tiers"]) for k in DIMS}
    w_cur = np.array([kb["dimensions"][k]["weight"] for k in DIMS])
    # 事件级维度子分 → (ETF, 日) 取最高分事件的维度向量
    rows = []
    for _, r in ev.iterrows():
        x = [(r["sd"][k]["sub_score"] / mx[k]) if k in r["sd"] else 0.0 for k in DIMS]
        for code in MAPPER(r):
            rows.append({"etf": code, "d": r["t0"], **dict(zip(DIMS, x))})
    m = pd.DataFrame(rows)
    nz = panel[panel["news"] == 1][["etf", "d", "dstr", "U"]].copy()
    nz["hi"] = nz["U"] >= nz["U"].quantile(0.8)        # "高反应格"：有新闻格中 U 前 20%
    days = sorted(nz["dstr"].unique())
    cut = days[len(days) // 2]

    def cell_scores(w=None, pk=False):
        """每种方案：先算每条事件的分数，再在 (ETF, 日) 格内取最高。"""
        x = m[DIMS].to_numpy()
        s = x[:, 1] * x[:, [0, 2, 3]].mean(axis=1) if pk else x @ w
        return m.assign(s=s).groupby(["etf", "d"])["s"].max().rename("s").reset_index()

    # 训练期估计：格内主导事件（现行分最高者）的维度向量对 U 回归，系数截负、归一
    lead = m.assign(s=m[DIMS].to_numpy() @ np.array([kb["dimensions"][k]["weight"] for k in DIMS]))
    lead = lead.sort_values("s", ascending=False).groupby(["etf", "d"]).head(1)
    tr = nz[nz["dstr"] < cut].merge(lead, on=["etf", "d"])
    beta = np.linalg.lstsq(np.c_[np.ones(len(tr)), tr[DIMS].to_numpy()], tr["U"].to_numpy(), rcond=None)[0][1:]
    w_est = np.clip(beta, 0, None)
    w_est = w_est / w_est.sum() if w_est.sum() > 0 else np.ones(4) / 4
    print(f"  训练期（{days[0]}~{cut} 前）估计权重（非负、归一）：{dict(zip(DIMS, w_est.round(3)))}")
    test = nz[nz["dstr"] >= cut]
    tabs = {"现行": cell_scores(w_cur), "等权": cell_scores(np.ones(4) / 4),
            "估计(训练期)": cell_scores(w_est), "乘法P×K": cell_scores(pk=True)}
    tabs = {k: test.merge(v, on=["etf", "d"]) for k, v in tabs.items()}

    def hit(d):
        top = d["s"] >= np.quantile(d["s"], 0.9)
        return d["hi"].to_numpy()[top].mean()

    print(f"  测试期 {len(test)} 格，随机基线命中率 {test['hi'].mean():.3f}")
    for k, d in tabs.items():
        print(f"  测试期前10%命中率 {k}: {hit(d):.3f}")
    rng = np.random.default_rng(20261011)
    ea, eq = tabs["估计(训练期)"].reset_index(drop=True), tabs["等权"].reset_index(drop=True)
    diffs = []
    for _ in range(2000):
        i = rng.integers(0, len(ea), len(ea))
        diffs.append(hit(ea.iloc[i]) - hit(eq.iloc[i]))
    lo, hi_ = np.percentile(diffs, [2.5, 97.5])
    print(f"  估计 − 等权 差值 bootstrap 95% CI [{lo:+.3f}, {hi_:+.3f}] → "
          f"{'替换权重' if lo > 0 else '不替换（维持现行权重）'}")


def coverage(ev: pd.DataFrame, days) -> None:
    per = ev.groupby("t0").size()
    window = [d for d in days if d >= WINDOW_START]
    gaps = [d for d in window if per.get(d, 0) < 50]
    print(f"新闻覆盖：窗口内 {len(window)} 个交易日，事件 {len(ev)} 条，日均 {per.mean():.0f} 条；"
          f"事件数 <50 的交易日：{[str(g) for g in gaps] or '无'}")


if __name__ == "__main__":
    if "--mapping" in sys.argv and sys.argv[sys.argv.index("--mapping") + 1] == "bk":
        MAPPER = _bk_etfs
        print("映射：东财发布方板块代码（M2″）")
    prices, index, trading_days = load_prices()
    events = load_events(trading_days)
    last = max(d for d in trading_days if d <= events["t0"].max())
    last = trading_days[trading_days.index(last) - 2]   # CAR(0,+2) 需要后两日
    coverage(events, trading_days)
    pnl = h2_h7(prices, events, last)
    h3(index, events, last)
    h6(pnl, events)
