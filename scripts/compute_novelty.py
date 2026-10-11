"""离线批算全库事件的新颖度并回写 events.novelty（定义与参数见修订稿 §17，预注册冻结）。

用法（项目根目录，需 numpy/scipy，用系统 python3）：
    python3 -m scripts.compute_novelty

- IDF 表 validation/novelty_idf.json：首次运行由参照语料（发布时间 [2026-07-07 15:00, 2026-10-10 00:00)）
  生成并冻结；之后**只读不重建**（复制窗口沿用同一张表）。
- 只写 novelty 列，不触碰 score（冻结约定，§16）。可重复运行，结果确定。
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IDF_PATH = ROOT / "validation" / "novelty_idf.json"
REF_START, REF_END = "2026-07-07 15:00:00", "2026-10-10 00:00:00"


def main() -> None:
    from securities.novelty import batch_novelty, bigram_set, build_idf
    from securities.storage import Storage

    db = Storage(str(ROOT / "securities.db"))
    db.init_db()                                   # 确保 novelty 列已迁移
    con = sqlite3.connect(ROOT / "securities.db")
    rows = con.execute("SELECT id, title, content, publish_time FROM events").fetchall()
    con.close()
    items = [(i, pt, bigram_set(t, c)) for i, t, c, pt in rows]

    if IDF_PATH.exists():
        frozen = json.loads(IDF_PATH.read_text(encoding="utf-8"))
        idf, unseen = frozen["idf"], frozen["unseen"]
        print(f"沿用冻结 IDF：参照语料 {frozen['n_docs']} 条，二元组 {len(idf)} 个")
    else:
        # 参照语料按发布时间字符串比较（库内格式 "YYYY-MM-DD HH:MM:SS"）
        ref = [s for _, pt, s in items if REF_START <= str(pt).replace("T", " ") < REF_END]
        idf, unseen = build_idf(ref)
        IDF_PATH.write_text(json.dumps({"ref_start": REF_START, "ref_end": REF_END, "n_docs": len(ref),
                                        "unseen": unseen, "idf": idf}, ensure_ascii=False),
                            encoding="utf-8")
        print(f"已生成并冻结 IDF：参照语料 {len(ref)} 条，二元组 {len(idf)} 个 → {IDF_PATH.name}")

    out = batch_novelty(items, idf, unseen)
    pairs = [(i, v) for i, v in out.items() if v is not None]
    db.update_novelty(pairs)
    vals = sorted(v for _, v in pairs)
    print(f"已回写 {len(pairs)} 条（时间无法解析 {len(out) - len(pairs)} 条）；"
          f"中位数 {vals[len(vals) // 2]:.3f}，<0.5 占比 {sum(v < 0.5 for v in vals) / len(vals):.1%}")


if __name__ == "__main__":
    main()
