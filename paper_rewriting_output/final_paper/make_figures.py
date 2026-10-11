"""生成课程论文图 1–5（项目根目录运行：python3 paper_rewriting_output/final_paper/make_figures.py）。

图 1、4、5 从 securities.db 现算，并打印核对数字（须与 evidence_bank.md 的 E06/E07/E12/E13 一致）；
图 2、3 使用已登记的检验结果（E09–E11，来自 m2prime_event_study / m2c_clean_window 的输出）。
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import yaml
from matplotlib import font_manager
from scipy import stats

OUT = Path(__file__).resolve().parent / "figures"
OUT.mkdir(exist_ok=True)
for f in ["/mnt/c/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/msyh.ttc"]:
    if Path(f).exists():
        font_manager.fontManager.addfont(f)
        plt.rcParams["font.family"] = font_manager.FontProperties(fname=f).get_name()
        break
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 150
BLUE, GREY, RED = "#2563eb", "#9ca3af", "#b91c1c"
DIMS = ["entity_level", "action_strength", "event_type", "impact_scope"]
con = sqlite3.connect("securities.db")


def fig1() -> None:
    ev = pd.read_sql("select publish_time, fetched_at from events", con)
    ev["d"] = pd.to_datetime(ev["publish_time"].str[:10], errors="coerce")
    ev = ev[ev["d"].notna() & (ev["d"] >= "2026-06-08") & (ev["d"] <= "2026-10-11")]
    snap = ev[ev["fetched_at"] < "2026-10-01"].groupby("d").size()
    cont = ev[ev["fetched_at"] >= "2026-10-01"].groupby("d").size()
    print(f"[图1] 快照期：{len(snap)} 个发布日、{int(snap.sum())} 条；回填/增量：{len(cont)} 个发布日、{int(cont.sum())} 条")
    fig, ax = plt.subplots(figsize=(8, 3.2))
    ax.bar(snap.index, snap.values, width=0.9, color=RED, label="一期：8 次手动快照（2,219 条）")
    ax.bar(cont.index, cont.values, width=0.9, color=BLUE, label="回填 + 每日增量（连续覆盖）")
    ax.set_ylabel("当日事件数")
    ax.set_title("图 1  一期快照与回填后连续数据的每日事件数")
    ax.set_ylim(0, 1150)
    ax.legend(frameon=False, fontsize=8, loc="upper left", ncol=2)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(OUT / "fig1_sampling.png")


def fig2() -> None:
    cats = ["无新闻", "Q1", "Q2", "Q3", "Q4", "Q5"]
    lex = [0.863, 0.980, 0.836, 0.795, 0.997, 0.866]   # E09（M2′，标题词典）
    bk = [0.923, 0.762, 0.932, 0.912, 0.934, 0.884]    # E10（M2″，发布方板块代码）
    x = np.arange(len(cats))
    fig, ax = plt.subplots(figsize=(7, 3.4))
    ax.bar(x - 0.18, lex, 0.36, color=GREY, label="M2′ 标题词典映射")
    ax.bar(x + 0.18, bk, 0.36, color=BLUE, label="M2″ 发布方板块代码映射")
    ax.set_xticks(x, cats)
    ax.set_xlabel("格内最高分五分位（Q1 最低 → Q5 最高）")
    ax.set_ylabel("标准化反应 U 均值")
    ax.set_title("图 2  分数五档与标准化行业反应（60 个交易日，2,100 个观测）")
    ax.set_ylim(0, 1.25)
    ax.legend(frameon=False, fontsize=8, loc="upper center", ncol=2)
    fig.tight_layout()
    fig.savefig(OUT / "fig2_quintiles.png")


def fig3() -> None:
    groups = ["发布方板块代码\n（主分析，n=26 / 770）", "标题词典\n（稳健性，n=41 / 720）"]
    hi_mean, lo_mean = [1.574, 1.514], [0.899, 0.905]          # E11
    hi_med, lo_med = [0.642, 0.387], [0.268, 0.289]
    x = np.arange(2)
    fig, axes = plt.subplots(1, 2, figsize=(8, 3.3), sharey=False)
    for ax, hi, lo, t in [(axes[0], hi_mean, lo_mean, "均值"), (axes[1], hi_med, lo_med, "中位数")]:
        ax.bar(x - 0.18, hi, 0.36, color=BLUE, label="孤立高分格（分数 ≥ 6.05）")
        ax.bar(x + 0.18, lo, 0.36, color=GREY, label="对照格")
        ax.set_xticks(x, groups, fontsize=8)
        ax.set_title(f"U 的{t}", fontsize=10)
    axes[0].set_ylabel("标准化反应 U")
    axes[0].set_ylim(0, 2.1)
    axes[1].set_ylim(0, 0.85)
    axes[0].legend(frameon=False, fontsize=7, loc="upper center", ncol=1)
    fig.suptitle("图 3  孤立高分事件与对照的标准化反应（M2c）", fontsize=11)
    fig.tight_layout()
    fig.savefig(OUT / "fig3_clean_window.png")


def fig4() -> None:
    kb = yaml.safe_load(open("config/knowledge_base.yaml", encoding="utf-8"))
    w_cur = np.array([kb["dimensions"][d]["weight"] for d in DIMS])
    mx = {d: max(float(t["score"]) for t in kb["dimensions"][d]["tiers"]) for d in DIMS}
    rows = con.execute("select score_detail from events where fetched_at < '2026-10-01'").fetchall()
    x = np.array([[((json.loads(s) if s else {}).get(d) or {}).get("sub_score", 0.0) / mx[d] for d in DIMS]
                  for (s,) in rows])
    s_cur = x @ w_cur

    def jac(a, b, q=0.9):
        ta, tb = a >= np.quantile(a, q), b >= np.quantile(b, q)
        return (ta & tb).sum() / max(1, (ta | tb).sum())

    rng = np.random.default_rng(20261010)
    rho, jj = [], []
    for _ in range(2000):
        s = x @ rng.dirichlet(np.ones(4))
        rho.append(stats.spearmanr(s_cur, s)[0])
        jj.append(jac(s_cur, s))
    eq_r, eq_j = stats.spearmanr(s_cur, x.mean(axis=1))[0], jac(s_cur, x.mean(axis=1))
    print(f"[图4] n={len(x)}；等权 Spearman {eq_r:.3f}、Jaccard {eq_j:.2f}；随机权重中位数 {np.median(rho):.3f} / {np.median(jj):.2f}；"
          f"5% 分位 {np.percentile(rho, 5):.3f} / {np.percentile(jj, 5):.2f}")
    fig, axes = plt.subplots(1, 2, figsize=(8, 3.2))
    axes[0].hist(rho, bins=40, color=GREY)
    axes[0].axvline(eq_r, color=BLUE, lw=1.5, label=f"等权 {eq_r:.3f}")
    axes[0].set_title("与现行排序的 Spearman 相关", fontsize=10)
    axes[1].hist(jj, bins=40, color=GREY)
    axes[1].axvline(eq_j, color=BLUE, lw=1.5, label=f"等权 {eq_j:.2f}")
    axes[1].set_title("前 10% 事件的 Jaccard 重合度", fontsize=10)
    for ax in axes:
        ax.legend(frameon=False, fontsize=8)
        ax.set_ylabel("次数（2,000 组随机权重）")
    fig.suptitle("图 4  维度权重敏感性（2026 年 6—7 月样本，2,219 条）", fontsize=11)
    fig.tight_layout()
    fig.savefig(OUT / "fig4_weights.png")


def fig5() -> None:
    ev = pd.read_sql("select novelty, score_detail, publish_time from events", con)
    pt = ev["publish_time"].str.replace("T", " ")
    w = ev[(pt >= "2026-07-07 15:00:00") & (pt < "2026-10-10 00:00:00")].copy()
    w["tier"] = w["score_detail"].apply(
        lambda s: ((json.loads(s) if isinstance(s, str) and s else {}).get("action_strength") or {}).get("tier") or "未命中")
    tab = w.groupby("tier")["novelty"].mean().sort_values()
    print(f"[图5] 窗口 {len(w)} 条；新颖度中位数 {w['novelty'].median():.3f}；<0.5 占 {(w['novelty'] < 0.5).mean():.1%}；"
          + "；".join(f"{k} {v:.3f}" for k, v in tab.items()))
    fig, axes = plt.subplots(1, 2, figsize=(8.4, 3.3))
    axes[0].hist(w["novelty"].dropna(), bins=40, color=GREY)
    axes[0].axvline(0.5, color=RED, lw=1.2, ls="--", label="跟进/首发分界 0.5")
    axes[0].set_xlabel("新颖度 = 1 − 与此前 5 天新闻的最大相似度")
    axes[0].set_ylabel("事件数")
    axes[0].legend(frameon=False, fontsize=8)
    axes[1].barh(tab.index, tab.values, color=[RED if k == "正式生效" else BLUE for k in tab.index])
    for i, v in enumerate(tab.values):
        axes[1].text(v + 0.01, i, f"{v:.3f}", va="center", fontsize=8)
    axes[1].set_xlim(0, 1.0)   # 从 0 起画：各档差异本身很小，截断坐标会夸大差异
    axes[1].set_xlabel("新颖度均值")
    axes[1].set_title("按动作强度档", fontsize=10)
    fig.suptitle("图 5  新颖度分布与各动作档的新颖度（窗口语料）", fontsize=11)
    fig.tight_layout()
    fig.savefig(OUT / "fig5_novelty.png")


if __name__ == "__main__":
    fig1()
    fig2()
    fig3()
    fig4()
    fig5()
    print("图已输出到", OUT)
