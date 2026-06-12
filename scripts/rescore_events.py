"""一次性迁移：用 v2 知识库对库中全部事件重新打分并写入证据链。

背景：v1 旧分（虚高 6~8）压住 v2 新分（更严格），榜单看不出变化；
且旧 Top N 已有解析记录、流水线会跳过，AI 一句话理由出不来。
本脚本重打全部分数，并删除旧解析，让下一次 pipeline 对新 Top N 重新解析。

用法：python -m scripts.rescore_events
"""
import json
import sqlite3

from securities.models import NewsEvent
from securities.scoring import load_knowledge_base, score_event


def rescore(db_path: str = "securities.db",
            kb_path: str = "config/knowledge_base.yaml") -> None:
    kb = load_knowledge_base(kb_path)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT id, title, content FROM events").fetchall()
    for r in rows:
        event = NewsEvent(title=r["title"], content=r["content"] or "",
                          source="", url="", publish_time="", fetched_at="")
        score, detail = score_event(event, kb)
        conn.execute("UPDATE events SET score = ?, score_detail = ? WHERE id = ?",
                     (score, json.dumps(detail, ensure_ascii=False) if detail else None,
                      r["id"]))
    deleted = conn.execute("DELETE FROM analyses").rowcount
    conn.commit()
    conn.close()
    print(f"重打分 {len(rows)} 条事件，删除旧解析 {deleted} 条。"
          f"请重跑 python -m securities.pipeline 生成带理由的新解析。")


if __name__ == "__main__":
    rescore()
