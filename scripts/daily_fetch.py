"""每日定时抓取（只抓取+打分+入库，不调 LLM）：为 M2c 新窗口复制持续累积连续数据。

用法（任意目录均可，脚本会切到项目根目录）：
    python -m scripts.daily_fetch

- 东方财富：从库内东财最晚发布时间起，按游标往回补齐（电脑停机几天也能一次补上）；
- 其他启用的源（config/scoring.yaml 的 sources）：抓一次最新；
- 入库走 pipeline.ingest_events_by_day（打分 + 同日查重），与回填口径一致；
- 每次运行追加一行摘要到 logs/daily_fetch.log；单源失败只记日志，不重试、不影响其他源。

注意（修订稿 §13/§15）：M2c 复制检验使用入库时存下的 score；评分规则改造（分档、意外度、R1/R2）
若要重算分数，须另存新列，不得覆盖旧 score，否则复制检验测的就不是原体系。
"""

from __future__ import annotations

import os
import sqlite3
import sys
import traceback
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))   # 任务计划按文件路径调用时，工作目录不在项目内
LOG = ROOT / "logs" / "daily_fetch.log"


def _em_since(db_path: Path) -> str:
    con = sqlite3.connect(db_path)
    try:
        r = con.execute("SELECT max(publish_time) FROM events WHERE source LIKE '%东方财富%'").fetchone()[0]
    finally:
        con.close()
    return r or "1970-01-01 00:00:00"


def main() -> None:
    os.chdir(ROOT)
    import requests

    from securities.crawler import (_FETCHER_REGISTRY, em_collect_since, em_fetch_page,
                                    em_items_to_events)
    from securities.pipeline import _enabled_sources, ingest_events_by_day, load_config_kb
    from securities.storage import Storage

    config, kb = load_config_kb()
    db = Storage(str(ROOT / "securities.db"))
    db.init_db()
    parts = []

    since = _em_since(ROOT / "securities.db")
    try:
        sess = requests.Session()
        sess.trust_env = False
        sess.headers["User-Agent"] = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        items = em_collect_since(since, lambda c: em_fetch_page(c, 200, session=sess))
        n = ingest_events_by_day(em_items_to_events(items), db, config, kb)
        parts.append(f"东方财富 自{since}起 抓{len(items)} 入库{n}")
    except Exception as e:
        parts.append(f"东方财富 失败:{type(e).__name__}:{e}")

    enabled = _enabled_sources(config) or set(_FETCHER_REGISTRY)
    for name in sorted(enabled - {"东方财富"}):
        try:
            evs = _FETCHER_REGISTRY[name]()
            n = ingest_events_by_day(evs, db, config, kb)
            parts.append(f"{name} 抓{len(evs)} 入库{n}")
        except Exception as e:
            parts.append(f"{name} 失败:{type(e).__name__}:{e}")

    line = f"{datetime.now().isoformat(timespec='seconds')} | " + " | ".join(parts)
    LOG.parent.mkdir(exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(line)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        LOG.parent.mkdir(exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now().isoformat(timespec='seconds')} | 整体失败\n{traceback.format_exc()}\n")
        raise
