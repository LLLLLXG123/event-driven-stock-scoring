"""M2（V1 事件研究）：权重分数 vs 事件后行业板块市场反应的单调性检验。

用法：
    python3 scripts/m2_event_study.py fetch    # 拉取板块/指数行情到 validation/m2_cache/
    python3 scripts/m2_event_study.py compute  # 用缓存行情计算 AR/CAR 并出统计与图

方法要点（见 docs/plans/2026-07-10-M2-事件研究-实现计划.md）：
- 事件→板块：标题行业词典（与评分知识库近乎正交）；
- AR = 板块日收益 − 沪深300 日收益（market-adjusted）；异常成交 = 成交额/前20日均值；
- 15:00 前发布 T0=当日，否则下一交易日；(板块, T0) 聚合取组内最高分。
"""

from __future__ import annotations

import csv
import re
import sqlite3
import sys
from datetime import date, datetime, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "securities.db"
CACHE = ROOT / "validation" / "m2_cache"
OBS_CSV = ROOT / "validation" / "m2_observations.csv"
PNG = ROOT / "validation" / "m2_monotonicity.png"

START_DATE = "20260501"  # 留足前 20 交易日估计异常成交基线

# 行业词典：东财板块名 -> (标题关键词正则, 板块类型 industry/concept)
LEXICON: dict[str, tuple[str, str]] = {
    "半导体": (r"半导体|芯片|晶圆|光刻|存储|封测|电子气体|EDA|GPU|SoC", "industry"),
    "消费电子": (r"消费电子|苹果|iPhone|MacBook|智能眼镜|可穿戴", "industry"),
    "电子元件": (r"PCB|覆铜板|电子元件|被动元件|电容", "industry"),
    "光学光电子": (r"面板|OLED|玻璃基板|显示器件|光学", "industry"),
    "电池": (r"锂电|电池|储能", "industry"),
    "能源金属": (r"碳酸锂|锂矿|镍|钴", "industry"),
    "小金属": (r"钨|钼|稀土|锑|锗", "industry"),
    "有色金属": (r"有色|铜|铝|锌", "industry"),
    "贵金属": (r"黄金|金价|金饰|白银|贵金属", "industry"),
    "钢铁行业": (r"钢铁|电工钢|取向钢", "industry"),
    "煤炭行业": (r"煤炭|焦煤|动力煤|存煤", "industry"),
    "石油行业": (r"石油|原油|油价|成品油|油轮", "industry"),
    "燃气": (r"天然气|燃气", "industry"),
    "电力行业": (r"电力|发电|电价", "industry"),
    "电网设备": (r"电网|特高压|输变电", "industry"),
    "光伏设备": (r"光伏|多晶硅|硅片|组件价格", "industry"),
    "风电设备": (r"风电", "industry"),
    "汽车整车": (r"汽车|新能源车|整车|蔚来|小鹏|比亚迪|车企", "industry"),
    "汽车零部件": (r"零部件|智能座舱|智驾", "industry"),
    "银行": (r"(?<!央)(?<!人民)银行", "industry"),
    "证券": (r"券商|证券公司|投行业务", "industry"),
    "保险": (r"保险", "industry"),
    "房地产开发": (r"房地产|楼市|宅地|房企|土拍", "industry"),
    "化学制药": (r"医药|创新药|药业|集采药|仿制药", "industry"),
    "医疗器械": (r"医疗器械|心脏支架|IVD|体外诊断", "industry"),
    "航天航空": (r"军工|导弹|航天|战机|火箭炮|风洞", "industry"),
    "船舶制造": (r"船舶|造船", "industry"),
    "航运港口": (r"航运|港口|集运|海运", "industry"),
    "航空机场": (r"民航|机场|航空公司|航班", "industry"),
    "物流行业": (r"快递|物流|速递", "industry"),
    "工程机械": (r"工程机械|挖掘机", "industry"),
    "通用设备": (r"机床|减速器", "industry"),
    "化学制品": (r"化工|化学品|六氟", "industry"),
    "软件开发": (r"软件|操作系统|信创", "industry"),
    "通信设备": (r"光模块|光通信|光纤|通信设备", "industry"),
    "通信服务": (r"5G|6G|运营商|电信", "industry"),
    "游戏": (r"游戏|手游", "industry"),
    "文化传媒": (r"影视|电影|定档|传媒|短剧", "industry"),
    "珠宝首饰": (r"珠宝|金店", "industry"),
    "环保行业": (r"环保|污水|固废|垃圾焚烧", "industry"),
    "农牧饲渔": (r"农业|粮食|生猪|养殖|种业", "industry"),
    "食品饮料": (r"食品|乳业|饮料", "industry"),
    "酿酒行业": (r"白酒|啤酒|特供酒", "industry"),
    "家电行业": (r"家电|空调|冰箱", "industry"),
    "旅游酒店": (r"旅游|酒店|免签|景区", "industry"),
    "铁路公路": (r"高铁|铁路|公路", "industry"),
    "水泥建材": (r"水泥|建材", "industry"),
    "人工智能": (r"人工智能|AI|大模型|算力|智算|机器人", "concept"),
    "低空经济": (r"低空经济|eVTOL", "concept"),
    "数字货币": (r"数字货币|稳定币|数字人民币", "concept"),
}

CLOSE = time(15, 0)


def match_boards(title: str) -> list[str]:
    """标题→板块列表（去重、按词典序稳定）。"""
    hits = []
    for board, (pat, _) in LEXICON.items():
        if re.search(pat, title) and board not in hits:
            hits.append(board)
    return hits


def align_t0(publish: datetime, trading_days: list[date]) -> date | None:
    """事件可被市场反应的首个交易日；超出日历返回 None。"""
    d, t = publish.date(), publish.time()
    for td in trading_days:
        if td > d or (td == d and t <= CLOSE):
            return td
    return None


def _load_events():
    con = sqlite3.connect(DB)
    return con.execute("SELECT id, title, publish_time, score FROM events").fetchall()


# ---- 东财接口直连（akshare 封装在本机代理/限流环境下不稳，自带取数器） ----

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    " (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
    "Referer": "https://quote.eastmoney.com/",
    "Accept": "application/json",
}
_PACE_SECONDS = 1.5  # 东财反爬阈值内的请求间隔


def _em_get(url: str, params: dict) -> dict:
    import time as _time

    import requests

    sess = requests.Session()
    sess.trust_env = False  # 忽略环境代理，直连
    sess.headers.update(_HEADERS)
    last = None
    for i, backoff in enumerate((0, 5, 20, 60)):
        if backoff:
            print(f"    重试 {i}/3，等待 {backoff}s ...")
            _time.sleep(backoff)
        try:
            r = sess.get(url, params=params, timeout=15)
            if r.status_code == 200 and r.text.startswith("{"):
                _time.sleep(_PACE_SECONDS)
                return r.json()
            last = f"HTTP {r.status_code}"
        except Exception as e:
            last = f"{type(e).__name__}: {e}"
    raise RuntimeError(f"东财接口不可用: {last}")


def _em_board_codes(kind: str) -> dict[str, str]:
    """板块名 -> BK 代码。kind: industry(t:2) / concept(t:3)。"""
    t = "2" if kind == "industry" else "3"
    out: dict[str, str] = {}
    for pn in range(1, 8):
        data = _em_get(
            "https://push2.eastmoney.com/api/qt/clist/get",
            {
                "pn": pn, "pz": 100, "po": 1, "np": 1, "fltt": 2, "invt": 2,
                "fid": "f3", "fs": f"m:90 t:{t} f:!50", "fields": "f12,f14",
            },
        )
        rows = (data.get("data") or {}).get("diff") or []
        if not rows:
            break
        for r in rows:
            out[r["f14"]] = r["f12"]
    return out


def _em_kline_csv(secid: str, out_path: Path) -> int:
    """拉日 K（日期/收盘/成交额）写 CSV，返回天数。"""
    end = date.today().strftime("%Y%m%d")
    data = _em_get(
        "https://push2his.eastmoney.com/api/qt/stock/kline/get",
        {
            "secid": secid, "fields1": "f1", "fields2": "f51,f53,f57",
            "klt": 101, "fqt": 0, "beg": START_DATE, "end": end,
        },
    )
    klines = (data.get("data") or {}).get("klines") or []
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["日期", "收盘", "成交额"])
        for line in klines:
            d, close, amount = line.split(",")
            w.writerow([d, close, amount])
    return len(klines)


def fetch() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)

    idx_path = CACHE / "index_000300.csv"
    if not idx_path.exists():
        n = _em_kline_csv("1.000300", idx_path)
        print(f"沪深300: {n} 天")

    codes = {}
    codes.update({n: (c, "industry") for n, c in _em_board_codes("industry").items()})
    codes.update({n: (c, "concept") for n, c in _em_board_codes("concept").items()})
    print(f"东财板块名录: {len(codes)} 个")

    needed = sorted({b for _, title, _, _ in _load_events() for b in match_boards(title)})
    print(f"词典命中需拉取板块: {len(needed)} 个")
    for board in needed:
        out = CACHE / f"board_{board}.csv"
        if out.exists():
            print(f"  {board}: 已缓存，跳过")
            continue
        if board not in codes:
            print(f"  [跳过] {board}: 不在东财板块名录，请修词典")
            continue
        try:
            n = _em_kline_csv(f"90.{codes[board][0]}", out)
            print(f"  {board}: {n} 天")
        except Exception as e:
            print(f"  [失败] {board}: {e}")


def compute() -> None:
    import numpy as np
    import pandas as pd
    from scipy import stats

    idx = pd.read_csv(CACHE / "index_000300.csv", parse_dates=["日期"])
    idx["d"] = idx["日期"].dt.date
    idx = idx.set_index("d")
    idx["ret"] = idx["收盘"].pct_change()
    trading_days = sorted(idx.index)

    boards: dict[str, pd.DataFrame] = {}
    for f in CACHE.glob("board_*.csv"):
        name = f.stem[len("board_"):]
        df = pd.read_csv(f, parse_dates=["日期"])
        df["d"] = df["日期"].dt.date
        df = df.set_index("d").sort_index()
        df["ret"] = df["收盘"].pct_change()
        df["ar"] = df["ret"] - idx["ret"]
        df["vol_base"] = df["成交额"].rolling(20).mean().shift(1)
        df["abn_vol"] = df["成交额"] / df["vol_base"]
        boards[name] = df

    # (板块, T0) 聚合：组内取最高分
    obs: dict[tuple[str, date], float] = {}
    for _, title, pub, score in _load_events():
        t0 = align_t0(datetime.fromisoformat(pub), trading_days)
        if t0 is None:
            continue
        for b in match_boards(title):
            if b not in boards:
                continue
            key = (b, t0)
            obs[key] = max(obs.get(key, 0.0), score)

    rows = []
    for (b, t0), score in obs.items():
        df = boards[b]
        pos = df.index.get_indexer([t0])[0]
        if pos < 0 or pos + 2 >= len(df) or np.isnan(df["ar"].iloc[pos]):
            continue
        ar0 = abs(df["ar"].iloc[pos])
        car3 = abs(df["ar"].iloc[pos : pos + 3].sum())
        av = df["abn_vol"].iloc[pos]
        rows.append((b, t0.isoformat(), score, ar0, car3, av))

    with open(OBS_CSV, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["board", "t0", "score", "abs_ar_t0", "abs_car_t3", "abn_vol"])
        w.writerows(rows)

    n = len(rows)
    print(f"有效观测 (板块,日): {n}，覆盖板块 {len({r[0] for r in rows})} 个")
    if n < 30:
        print("观测不足 30，只出描述统计")

    scores = np.array([r[2] for r in rows])
    ar0 = np.array([r[3] for r in rows])
    car3 = np.array([r[4] for r in rows])
    av = np.array([r[5] for r in rows])

    for name, y in [("|AR(T0)|", ar0), ("|CAR(T0..T0+2)|", car3), ("异常成交", av)]:
        m = ~np.isnan(y)
        rho, p = stats.spearmanr(scores[m], y[m])
        print(f"Spearman(分数, {name}): rho={rho:.3f}, p={p:.4f}, n={m.sum()}")

    # 分数分档（观测少用三分位）
    k = 5 if n >= 100 else 3
    qs = np.quantile(scores, np.linspace(0, 1, k + 1))
    qs[-1] += 1e-9
    labels, means_car, means_av = [], [], []
    print(f"\n分数{k}档（低→高）：")
    print(f"{'档':<3} {'分数区间':<14} {'n':>4} {'均|AR0|':>8} {'均|CAR3|':>9} {'均异常成交':>10}")
    for i in range(k):
        m = (scores >= qs[i]) & (scores < qs[i + 1])
        mc, mv = car3[m].mean(), np.nanmean(av[m])
        labels.append(f"Q{i+1}")
        means_car.append(mc)
        means_av.append(mv)
        print(
            f"Q{i+1:<2} [{qs[i]:5.2f},{qs[i+1]:5.2f}) {m.sum():>4} "
            f"{ar0[m].mean()*100:>7.2f}% {mc*100:>8.2f}% {mv:>10.2f}"
        )

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    matplotlib.rcParams["font.sans-serif"] = ["Noto Sans CJK SC", "WenQuanYi Micro Hei", "SimHei"]
    matplotlib.rcParams["axes.unicode_minus"] = False
    fig, ax1 = plt.subplots(figsize=(7, 4.2), dpi=150)
    x = np.arange(k)
    ax1.bar(x, [v * 100 for v in means_car], width=0.55, color="#2563eb", alpha=0.85)
    ax1.set_xticks(x, labels)
    ax1.set_xlabel("事件权重分档（低 → 高）")
    ax1.set_ylabel("|CAR(T0..T0+2)| 均值 (%)", color="#2563eb")
    ax2 = ax1.twinx()
    ax2.plot(x, means_av, "o-", color="#dc2626")
    ax2.set_ylabel("异常成交倍数均值", color="#dc2626")
    ax1.set_title(f"权重分档 vs 事件后市场反应（n={n}）")
    fig.tight_layout()
    fig.savefig(PNG)
    print(f"\n图已存 {PNG}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "fetch":
        fetch()
    elif cmd == "compute":
        compute()
    else:
        sys.exit(__doc__)
