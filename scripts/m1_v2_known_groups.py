"""M1（V2 已知群组检验）：导出待标样本 / 分析已标样本。

用法：
    python3 scripts/m1_v2_known_groups.py export   # 生成 validation/m1_sample_to_label.csv
    python3 scripts/m1_v2_known_groups.py analyze  # 读 validation/m1_labels.csv 出统计

标注类别（预期显著性排序）：MP 货币政策 > FI 财政产业政策 > IN 行业供需贸易
> CO 公司事件 > NS 日常资讯/噪声；XX 无法判断/非财经（剔除）。
"""

from __future__ import annotations

import csv
import random
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "securities.db"
OUT_DIR = ROOT / "validation"
SAMPLE_CSV = OUT_DIR / "m1_sample_to_label.csv"
LABELS_CSV = OUT_DIR / "m1_labels.csv"

SEED = 42
N_SAMPLE = 200
GROUP_ORDER = ["NS", "CO", "IN", "FI", "MP"]  # 预期显著性升序
GROUP_NAMES = {
    "MP": "货币政策",
    "FI": "财政产业政策",
    "IN": "行业供需贸易",
    "CO": "公司事件",
    "NS": "日常资讯/噪声",
}


def export() -> None:
    con = sqlite3.connect(DB)
    ids = [r[0] for r in con.execute("SELECT id FROM events ORDER BY id")]
    random.seed(SEED)
    picked = sorted(random.sample(ids, N_SAMPLE))
    rows = con.execute(
        f"SELECT id, title FROM events WHERE id IN ({','.join('?' * len(picked))}) ORDER BY id",
        picked,
    ).fetchall()
    OUT_DIR.mkdir(exist_ok=True)
    with open(SAMPLE_CSV, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["id", "title", "group"])  # group 留空待标，标注时不给分数防锚定
        w.writerows([(i, t, "") for i, t in rows])
    print(f"exported {len(rows)} rows -> {SAMPLE_CSV}")


def analyze() -> None:
    import numpy as np
    from scipy import stats

    con = sqlite3.connect(DB)
    score_by_id = dict(con.execute("SELECT id, score FROM events"))

    groups: dict[str, list[float]] = {g: [] for g in GROUP_ORDER}
    dropped = 0
    with open(LABELS_CSV, encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            g = row["group"].strip().upper()
            if g == "XX" or g not in groups:
                dropped += 1
                continue
            groups[g].append(float(score_by_id[int(row["id"])]))

    print(f"{'组':<4} {'类别':<10} {'n':>4} {'均值':>7} {'中位数':>7} {'IQR':>13}")
    for g in reversed(GROUP_ORDER):
        s = np.array(groups[g])
        if len(s) == 0:
            print(f"{g:<4} {GROUP_NAMES[g]:<10} {0:>4}")
            continue
        q1, q3 = np.percentile(s, [25, 75])
        print(
            f"{g:<4} {GROUP_NAMES[g]:<10} {len(s):>4} {s.mean():>7.2f} "
            f"{np.median(s):>7.2f} [{q1:5.2f}, {q3:5.2f}]"
        )
    print(f"剔除 XX/无效: {dropped}")

    filled = [g for g in GROUP_ORDER if groups[g]]
    if len(filled) < 2:
        print("有效组不足，无法检验")
        return

    kw = stats.kruskal(*[groups[g] for g in filled])
    print(f"\nKruskal-Wallis: H={kw.statistic:.2f}, p={kw.pvalue:.2e}")

    rank_of = {g: i for i, g in enumerate(GROUP_ORDER)}
    xs = [rank_of[g] for g in filled for _ in groups[g]]
    ys = [v for g in filled for v in groups[g]]
    rho, p = stats.spearmanr(xs, ys)
    print(f"Spearman(预期组序, 分数): rho={rho:.3f}, p={p:.2e}")

    print("\n相邻组对单侧 Mann-Whitney U（备择：高显著组分数更大）:")
    for hi, lo in zip(reversed(filled), list(reversed(filled))[1:]):
        u = stats.mannwhitneyu(groups[hi], groups[lo], alternative="greater")
        print(f"  {hi} > {lo}: U={u.statistic:.0f}, p={u.pvalue:.4f}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "export":
        export()
    elif cmd == "analyze":
        analyze()
    else:
        sys.exit(__doc__)
