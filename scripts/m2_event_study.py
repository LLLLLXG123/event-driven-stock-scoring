"""M2（V1 事件研究）：权重分数 vs 事件后行业板块市场反应的单调性检验。

用法：
    python3 scripts/m2_event_study.py fetch    # 拉取板块/指数行情到 validation/m2_cache/（已缓存跳过）
    python3 scripts/m2_event_study.py fetch --refresh  # 重拉沪深300与全部 ETF 到最新（M2′ 用）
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

START_DATE = "20260301"  # 留足 M2′ 的 [-60,-11] 波动估计窗与 20 日成交基线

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

# 板块 -> 行业ETF代理（东财板块行情接口封IP后改腾讯接口，交易所品种全覆盖；
# 多板块可共用同一ETF，观测按ETF聚合去重）。取数时校验名称并剔除空数据。
BOARD_ETF: dict[str, str] = {
    "半导体": "sh512480",
    "消费电子": "sz159732",
    "电子元件": "sz159997",
    "电池": "sz159755",
    "能源金属": "sh512400",
    "小金属": "sh512400",
    "有色金属": "sh512400",
    "贵金属": "sh518880",
    "钢铁行业": "sh515210",
    "煤炭行业": "sh515220",
    "石油行业": "sz159930",
    "电力行业": "sz159611",
    "光伏设备": "sh515790",
    "汽车整车": "sh516110",
    "汽车零部件": "sh516110",
    "银行": "sh512800",
    "证券": "sh512000",
    "保险": "sh512070",
    "房地产开发": "sh512200",
    "化学制药": "sh512010",
    "医疗器械": "sz159883",
    "航天航空": "sh512660",
    "船舶制造": "sh512660",
    "工程机械": "sz159886",
    "通用设备": "sz159886",
    "化学制品": "sz159870",
    "软件开发": "sh515230",
    "通信设备": "sh515880",
    "通信服务": "sh515050",
    "游戏": "sz159869",
    "文化传媒": "sh512980",
    "环保行业": "sh512580",
    "农牧饲渔": "sz159825",
    "食品饮料": "sh515170",
    "酿酒行业": "sh512690",
    "家电行业": "sz159996",
    "旅游酒店": "sz159766",
    "水泥建材": "sz159745",
    "人工智能": "sz159819",
    "数字货币": "sz159851",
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


# ---- 腾讯行情接口（东财数据接口封IP后的替代源，交易所品种全覆盖） ----

_TX_KLINE = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
_PACE_SECONDS = 1.0


def _tx_kline_csv(code: str, out_path: Path) -> tuple[int, str]:
    """拉日 K（日期/收盘/成交量）写 CSV，返回 (天数, 品种名)。"""
    import time as _time

    import requests

    start = f"{START_DATE[:4]}-{START_DATE[4:6]}-{START_DATE[6:]}"
    end = date.today().isoformat()
    sess = requests.Session()
    sess.trust_env = False  # 忽略环境代理，直连
    sess.headers["User-Agent"] = "Mozilla/5.0"
    last = None
    for i, backoff in enumerate((0, 5, 20)):
        if backoff:
            print(f"    重试 {i}/2，等待 {backoff}s ...")
            _time.sleep(backoff)
        try:
            r = sess.get(
                _TX_KLINE,
                params={"param": f"{code},day,{start},{end},640,qfq"},
                timeout=15,
            )
            if r.status_code != 200:
                last = f"HTTP {r.status_code}"
                continue
            node = (r.json().get("data") or {}).get(code) or {}
            rows = node.get("qfqday") or node.get("day") or []
            name = (node.get("qt", {}).get(code) or ["", ""])[1]
            with open(out_path, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["日期", "收盘", "成交量"])
                for row in rows:
                    w.writerow([row[0], row[2], row[5]])  # date, close, volume
            _time.sleep(_PACE_SECONDS)
            return len(rows), name
        except Exception as e:
            last = f"{type(e).__name__}: {e}"
    raise RuntimeError(f"腾讯接口不可用: {last}")


def fetch(refresh: bool = False) -> None:
    """refresh=True：覆盖重拉沪深300与 BOARD_ETF 全部 ETF（不再只拉库内事件命中的板块）。"""
    CACHE.mkdir(parents=True, exist_ok=True)

    idx_path = CACHE / "index_000300.csv"
    if refresh or not idx_path.exists():
        n, name = _tx_kline_csv("sh000300", idx_path)
        print(f"沪深300({name}): {n} 天")

    needed_boards = (sorted(BOARD_ETF) if refresh else
                     sorted({b for _, title, _, _ in _load_events() for b in match_boards(title)}))
    no_proxy = [b for b in needed_boards if b not in BOARD_ETF]
    codes = sorted({BOARD_ETF[b] for b in needed_boards if b in BOARD_ETF})
    print(f"词典命中板块 {len(needed_boards)} 个，其中无ETF代理跳过: {no_proxy}")
    print(f"需拉取ETF: {len(codes)} 只")
    for code in codes:
        out = CACHE / f"etf_{code}.csv"
        if out.exists() and not refresh:
            print(f"  {code}: 已缓存，跳过")
            continue
        try:
            n, name = _tx_kline_csv(code, out)
            if n == 0:
                out.unlink(missing_ok=True)
                print(f"  [空数据剔除] {code} {name}")
            else:
                print(f"  {code} {name}: {n} 天")
        except Exception as e:
            print(f"  [失败] {code}: {e}")


def compute() -> None:
    import numpy as np
    import pandas as pd
    from scipy import stats

    idx = pd.read_csv(CACHE / "index_000300.csv", parse_dates=["日期"])
    idx["d"] = idx["日期"].dt.date
    idx = idx.set_index("d")
    idx["ret"] = idx["收盘"].pct_change()
    trading_days = sorted(idx.index)

    etfs: dict[str, pd.DataFrame] = {}
    for f in CACHE.glob("etf_*.csv"):
        code = f.stem[len("etf_"):]
        df = pd.read_csv(f, parse_dates=["日期"])
        df["d"] = df["日期"].dt.date
        df = df.set_index("d").sort_index()
        df["ret"] = df["收盘"].pct_change()
        df["ar"] = df["ret"] - idx["ret"]
        df["vol_base"] = df["成交量"].shift(1).rolling(20).mean()
        df["abn_vol"] = df["成交量"] / df["vol_base"]
        etfs[code] = df

    # (ETF, T0) 聚合：组内取最高分（多板块共用ETF自然去重）
    obs: dict[tuple[str, date], float] = {}
    for _, title, pub, score in _load_events():
        t0 = align_t0(datetime.fromisoformat(pub), trading_days)
        if t0 is None:
            continue
        for b in match_boards(title):
            code = BOARD_ETF.get(b)
            if code is None or code not in etfs:
                continue
            key = (code, t0)
            obs[key] = max(obs.get(key, 0.0), score)

    rows = []
    for (b, t0), score in obs.items():
        df = etfs[b]
        pos = df.index.get_indexer([t0])[0]
        if pos < 0 or pos + 2 >= len(df) or np.isnan(df["ar"].iloc[pos]):
            continue
        ar0 = abs(df["ar"].iloc[pos])
        car3 = abs(df["ar"].iloc[pos : pos + 3].sum())
        av = df["abn_vol"].iloc[pos]
        rows.append((b, t0.isoformat(), score, ar0, car3, av))

    with open(OBS_CSV, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["etf", "t0", "score", "abs_ar_t0", "abs_car_t3", "abn_vol"])
        w.writerows(rows)

    n = len(rows)
    print(f"有效观测 (ETF,日): {n}，覆盖ETF {len({r[0] for r in rows})} 只")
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

    # 运行环境无中文字体，图内文案用英文（对外材料另行配字体重绘）
    fig, ax1 = plt.subplots(figsize=(7, 4.2), dpi=150)
    x = np.arange(k)
    ax1.bar(x, [v * 100 for v in means_car], width=0.55, color="#2563eb", alpha=0.85)
    ax1.set_xticks(x, labels)
    ax1.set_xlabel("Event score quantile (low to high)")
    ax1.set_ylabel("Mean |CAR(T0..T0+2)| (%)", color="#2563eb")
    ax2 = ax1.twinx()
    ax2.plot(x, means_av, "o-", color="#dc2626")
    ax2.set_ylabel("Mean abnormal volume", color="#dc2626")
    ax1.set_title(f"Score quantile vs post-event sector reaction (n={n})")
    fig.tight_layout()
    fig.savefig(PNG)
    print(f"\n图已存 {PNG}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "fetch":
        fetch(refresh="--refresh" in sys.argv)
    elif cmd == "compute":
        compute()
    else:
        sys.exit(__doc__)
