"""离线批算全库事件的评分 v3 并回写 events.score_v3 / score_detail_v3（修订稿 §19）。

用法（项目根目录）：
    python3 -m scripts.compute_score_v3

只写 v3 两列，不触碰 v2 的 score / score_detail（冻结约定 §16）。可重复运行，结果确定。
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    from securities.models import NewsEvent
    from securities.scoring import load_knowledge_base, score_event_v3
    from securities.storage import Storage

    kb3 = load_knowledge_base(str(ROOT / "config" / "knowledge_base_v3.yaml"))
    db = Storage(str(ROOT / "securities.db"))
    db.init_db()                                   # 确保 v3 两列已迁移
    con = sqlite3.connect(ROOT / "securities.db")
    rows = con.execute("SELECT id, title, content FROM events").fetchall()
    con.close()
    out = []
    for i, t, c in rows:
        e = NewsEvent(title=t or "", content=c or "", source="", url="", publish_time="", fetched_at="")
        s, d = score_event_v3(e, kb3)
        out.append((i, s, d))
    db.update_score_v3(out)
    print(f"已回写 score_v3：{len(out)} 条")


if __name__ == "__main__":
    main()
