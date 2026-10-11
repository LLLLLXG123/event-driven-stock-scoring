"""回填东方财富 7×24 快讯的历史空窗（理论修订稿 R3：M2′ 需要连续数据）。

用法（项目根目录）：
    python3 -m scripts.backfill_eastmoney                  # 从最新往回补到库内最晚发布时间
    python3 -m scripts.backfill_eastmoney --since "2026-07-07 14:49:10"

两阶段，可中断续跑：
1. 抓取：从最新一页按游标往回翻，原始条目逐页追加到 em_backfill_cache.jsonl（断点状态记在同名 .state）；
   限速 1.5 秒/页；单页失败最多重试 2 次（5 秒、20 秒）后**中止并保留断点**——绝不重试风暴
   （东财 push2his 曾因 akshare 重试风暴封禁本机 IP）。
2. 入库：读缓存，只取发布时间晚于 since 的条目，走 pipeline.ingest_events_by_day（打分 + 同日查重）。
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "em_backfill_cache.jsonl"
STATE = ROOT / "em_backfill_cache.state"
PACE_SECONDS = 1.5
BACKOFFS = (5, 20)


def _db_latest_publish(db_path: Path) -> str:
    con = sqlite3.connect(db_path)
    try:
        return con.execute("SELECT max(publish_time) FROM events").fetchone()[0]
    finally:
        con.close()


def crawl(since: str) -> int:
    """阶段一：翻页直到本页最早一条早于 since。返回本次新抓页数。"""
    import requests

    from securities.crawler import em_fetch_page

    sess = requests.Session()
    sess.trust_env = False
    sess.headers["User-Agent"] = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    if state.get("done"):
        print("缓存已完整（.state 标记 done），跳过抓取")
        return 0
    cursor = state.get("cursor", "")
    pages = 0
    while True:
        for attempt in range(len(BACKOFFS) + 1):
            try:
                items, nxt = em_fetch_page(cursor, 200, session=sess)
                break
            except Exception as e:  # 网络/接口异常：有限重试
                if attempt == len(BACKOFFS):
                    print(f"连续失败，中止（断点已保存，可直接重跑续抓）：{e}")
                    sys.exit(1)
                print(f"  失败：{e}；{BACKOFFS[attempt]} 秒后重试")
                time.sleep(BACKOFFS[attempt])
        if not items:
            print("接口返回空页，视为到底")
            STATE.write_text(json.dumps({"cursor": cursor, "done": True}), encoding="utf-8")
            return pages
        with open(CACHE, "a", encoding="utf-8") as f:
            for it in items:
                f.write(json.dumps(it, ensure_ascii=False) + "\n")
        pages += 1
        oldest = min(str(it.get("showTime")) for it in items)
        done = oldest < since or not nxt
        STATE.write_text(json.dumps({"cursor": nxt, "done": done}), encoding="utf-8")
        print(f"  第 {pages} 页：{len(items)} 条，最早 {oldest}")
        if done:
            return pages
        cursor = nxt
        time.sleep(PACE_SECONDS)


def ingest(since: str) -> None:
    """阶段二：缓存 → 打分 → 同日查重 → 入库。"""
    from securities.crawler import em_items_to_events
    from securities.pipeline import ingest_events_by_day, load_config_kb
    from securities.storage import Storage

    seen, items = set(), []
    with open(CACHE, encoding="utf-8") as f:
        for line in f:
            it = json.loads(line)
            if str(it.get("showTime")) > since and it.get("code") not in seen:
                seen.add(it.get("code"))
                items.append(it)
    events = em_items_to_events(items)
    config, kb = load_config_kb()
    db = Storage(str(ROOT / "securities.db"))
    db.init_db()
    n = ingest_events_by_day(events, db, config, kb)
    days = sorted({e.publish_time[:10] for e in events})
    print(f"缓存中晚于 {since} 的条目 {len(events)} 条，覆盖 {len(days)} 天"
          f"（{days[0] if days else '-'} ~ {days[-1] if days else '-'}），新入库 {n} 条")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--since", help="补到此发布时间为止（默认库内最晚发布时间）")
    args = ap.parse_args()
    since = args.since or _db_latest_publish(ROOT / "securities.db")
    print(f"回填起点（不含）：{since}")
    crawl(since)
    ingest(since)


if __name__ == "__main__":
    main()
