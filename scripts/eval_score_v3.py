"""评分 v3 的预注册评估（修订稿 §19）：C1 已知群组不退化 / C2 倒挂消除 / C3 区分效度改善 + 消融。

用法（项目根目录）：
    python3 -m scripts.eval_score_v3
"""

from __future__ import annotations

import csv
import sqlite3

import numpy as np
from scipy import stats

from securities.models import NewsEvent
from securities.scoring import load_knowledge_base, score_event, score_event_v3

GROUP_ORDER = ["NS", "CO", "IN", "FI", "MP"]          # 与 M1 相同的预期显著性升序
REF_START, REF_END = "2026-07-07 15:00:00", "2026-10-10 00:00:00"


def _events():
    con = sqlite3.connect("securities.db")
    rows = con.execute("SELECT id, title, content, publish_time FROM events").fetchall()
    con.close()
    return {i: (NewsEvent(title=t or "", content=c or "", source="", url="", publish_time=p or "",
                          fetched_at=""), p or "") for i, t, c, p in rows}


def _m1(scores: dict, labels: dict):
    ids = [i for i in labels if labels[i] in GROUP_ORDER]
    rank = {g: k for k, g in enumerate(GROUP_ORDER)}
    rho, p = stats.spearmanr([rank[labels[i]] for i in ids], [scores[i] for i in ids])
    grp = {g: np.array([scores[i] for i in ids if labels[i] == g]) for g in GROUP_ORDER}
    med = {g: float(np.median(v)) for g, v in grp.items() if len(v)}
    mw = stats.mannwhitneyu(grp["CO"], grp["IN"], alternative="greater").pvalue
    return rho, p, med, mw


def _len_rho(scores: dict, ev: dict) -> float:
    ids = [i for i, (_, p) in ev.items() if REF_START <= p.replace("T", " ") < REF_END]
    return stats.spearmanr([scores[i] for i in ids], [len(ev[i][0].content) for i in ids])[0]


def main() -> None:
    kb2 = load_knowledge_base("config/knowledge_base.yaml")
    kb3 = load_knowledge_base("config/knowledge_base_v3.yaml")
    ev = _events()
    with open("validation/m1_labels.csv", encoding="utf-8-sig") as f:
        labels = {int(r["id"]): r["group"] for r in csv.DictReader(f)}
    variants = {
        "v2（现行）": lambda e: score_event(e, kb2)[0],
        "v3（R1+R2+L）": lambda e: score_event_v3(e, kb3)[0],
        "只加 R1": lambda e: score_event_v3(e, kb3, r2=False, lead=False)[0],
        "只加 R2": lambda e: score_event_v3(e, kb2, r2=True, lead=False)[0],
        "只加 L": lambda e: score_event_v3(e, kb2, r2=False, lead=True)[0],
    }
    res = {}
    for name, f in variants.items():
        sc = {i: f(e) for i, (e, _) in ev.items()}
        rho, p, med, mw = _m1(sc, labels)
        lr = _len_rho(sc, ev)
        sina = np.array([sc[i] for i, (e, _) in ev.items() if e.title.strip() and e.title.strip() == e.content.strip()])
        other = np.array([sc[i] for i, (e, _) in ev.items() if not (e.title.strip() and e.title.strip() == e.content.strip())])
        res[name] = (rho, p, med, mw, lr)
        print(f"{name:12s} M1 ρ={rho:.3f}(p={p:.1e}) 中位数 FI {med['FI']:.2f} IN {med['IN']:.2f} "
              f"CO {med['CO']:.2f} NS {med['NS']:.2f} | MW(CO>IN) p={mw:.3f} | ρ(分数,正文长度)={lr:.3f} "
              f"| 新浪全文型均值 {sina.mean():.2f} vs 其他 {other.mean():.2f}")

    r2v, _, _, _, l2 = res["v2（现行）"]
    rho, p, med, mw, l3 = res["v3（R1+R2+L）"]
    c1 = rho > 0.3 and p < 0.05 and med["FI"] > med["NS"] and rho >= r2v - 0.05
    c2 = med["IN"] >= med["CO"] and mw >= 0.05
    c3 = l3 <= l2 - 0.10
    print(f"\nC1 已知群组不退化：ρ_v3={rho:.3f}（需 >0.3、p<0.05、FI>NS 中位数、≥ ρ_v2−0.05={r2v - 0.05:.3f}）→ {'通过' if c1 else '未通过'}")
    print(f"C2 倒挂消除：IN 中位数 {med['IN']:.2f} ≥ CO {med['CO']:.2f} 且 MW(CO>IN) p={mw:.3f} ≥ 0.05 → {'通过' if c2 else '未通过'}")
    print(f"C3 区分效度：ρ_v3(长度)={l3:.3f} ≤ ρ_v2(长度)−0.10={l2 - 0.10:.3f} → {'通过' if c3 else '未通过'}")
    print(f"→ 采纳 v3：{'是（待用户确认后实施）' if c1 and c2 and c3 else '否，保持 v2'}")


if __name__ == "__main__":
    main()
