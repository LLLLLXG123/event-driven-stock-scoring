import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Set

from securities.models import NewsEvent, Analysis


class Storage:
    def __init__(self, path: str = "securities.db"):
        self.path = path

    @contextmanager
    def _conn(self):
        # 每条连接都带 busy_timeout：写冲突时等待而非立即 database is locked。
        # 用上下文管理器确保连接 commit 后关闭，不泄漏（sqlite3 自带的
        # __exit__ 只提交事务、并不关闭连接）。
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=3000")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_db(self):
        with self._conn() as c:
            # WAL 模式持久化在库文件里：允许「多读 + 单写」并发，大幅缓解
            # 多人同时访问时的 database is locked（设一次即长期生效）。
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("""
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT, content TEXT, source TEXT, url TEXT,
                    publish_time TEXT, fetched_at TEXT, score REAL,
                    UNIQUE(title, url)
                )
            """)
            # A2：匹配 get_events 的 ORDER BY，提速并随数据量增长不卡；IF NOT EXISTS 幂等，
            # 旧库下次 init_db（每进程一次）自动补建。
            c.execute(
                "CREATE INDEX IF NOT EXISTS idx_events_score_pub "
                "ON events(score DESC, publish_time DESC)"
            )
            c.execute("""
                CREATE TABLE IF NOT EXISTS analyses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id INTEGER, event_type TEXT, industry_chain TEXT,
                    beneficiaries TEXT, losers TEXT,
                    short_term_score REAL, long_term_score REAL,
                    confidence REAL, raw_llm TEXT, created_at TEXT,
                    UNIQUE(event_id)
                )
            """)
            self._ensure_column(c, "events", "score_detail", "TEXT")
            self._ensure_column(c, "events", "related_codes", "TEXT")
            self._ensure_column(c, "events", "novelty", "REAL")
            self._ensure_column(c, "events", "score_v3", "REAL")
            self._ensure_column(c, "events", "score_detail_v3", "TEXT")
            self._ensure_column(c, "analyses", "short_term_reason", "TEXT")
            self._ensure_column(c, "analyses", "long_term_reason", "TEXT")

    @staticmethod
    def _ensure_column(c, table: str, col: str, decl: str):
        # 仅供内部用常量调用；PRAGMA/ALTER 不支持占位符，故强制纯标识符
        assert table.isidentifier() and col.isidentifier()
        cols = [row[1] for row in c.execute(f"PRAGMA table_info({table})").fetchall()]
        if col not in cols:
            c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")

    def save_events(self, events: List[NewsEvent]):
        with self._conn() as c:
            for e in events:
                c.execute("""
                    INSERT OR IGNORE INTO events
                    (title, content, source, url, publish_time, fetched_at, score, score_detail,
                     related_codes)
                    VALUES (?,?,?,?,?,?,?,?,?)
                """, (e.title, e.content, e.source, e.url,
                      e.publish_time, e.fetched_at, e.score,
                      json.dumps(e.score_detail, ensure_ascii=False) if e.score_detail else None,
                      json.dumps(e.related_codes) if e.related_codes else None))

    def get_events(self, limit: Optional[int] = None) -> List[NewsEvent]:
        """默认拉全量（limit=None）：时效重排/筛选需看到所有事件，UI 性能由渲染层分页保证。
        给 limit 仍可限量（测试/命令行复用）。"""
        sql = "SELECT * FROM events ORDER BY score DESC, publish_time DESC"
        with self._conn() as c:
            rows = (c.execute(sql + " LIMIT ?", (limit,)) if limit is not None
                    else c.execute(sql)).fetchall()
        return [self._row_to_event(r) for r in rows]

    def save_analysis(self, a: Analysis):
        with self._conn() as c:
            c.execute("""
                INSERT OR REPLACE INTO analyses
                (event_id, event_type, industry_chain, beneficiaries, losers,
                 short_term_score, long_term_score, confidence,
                 short_term_reason, long_term_reason, raw_llm, created_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
            """, (a.event_id, a.event_type, a.industry_chain,
                  json.dumps(a.beneficiaries, ensure_ascii=False),
                  json.dumps(a.losers, ensure_ascii=False),
                  a.short_term_score, a.long_term_score, a.confidence,
                  a.short_term_reason, a.long_term_reason,
                  a.raw_llm, a.created_at))

    def get_analysis_for_event(self, event_id: int) -> Optional[Analysis]:
        with self._conn() as c:
            r = c.execute(
                "SELECT * FROM analyses WHERE event_id=?", (event_id,)
            ).fetchone()
        return self._row_to_analysis(r) if r is not None else None

    def get_analyses_for_events(self, event_ids: List[int]) -> Dict[int, Analysis]:
        """一次查询拿到多个事件的解析，返回 {event_id: Analysis}。
        替代右栏「逐事件 get_analysis_for_event」的 N+1。无解析的 id 不在结果里。"""
        if not event_ids:
            return {}
        placeholders = ",".join("?" * len(event_ids))
        with self._conn() as c:
            rows = c.execute(
                f"SELECT * FROM analyses WHERE event_id IN ({placeholders})",
                tuple(event_ids),
            ).fetchall()
        return {r["event_id"]: self._row_to_analysis(r) for r in rows}

    @staticmethod
    def _row_to_analysis(r) -> Analysis:
        return Analysis(
            id=r["id"], event_id=r["event_id"], event_type=r["event_type"],
            industry_chain=r["industry_chain"],
            beneficiaries=json.loads(r["beneficiaries"]),
            losers=json.loads(r["losers"]),
            short_term_score=r["short_term_score"],
            long_term_score=r["long_term_score"],
            confidence=r["confidence"], raw_llm=r["raw_llm"],
            created_at=r["created_at"],
            short_term_reason=(r["short_term_reason"] or "")
                if "short_term_reason" in r.keys() else "",
            long_term_reason=(r["long_term_reason"] or "")
                if "long_term_reason" in r.keys() else "",
        )

    def get_analyzed_ids(self) -> Set[int]:
        """已有深度解析的事件 id 集合。一次查询，替代逐事件探测的 N+1。"""
        with self._conn() as c:
            rows = c.execute("SELECT event_id FROM analyses").fetchall()
        return {r["event_id"] for r in rows}

    def get_recent_events(self, days: int = 3) -> List[NewsEvent]:
        """按 fetched_at 取近 N 天事件，供跨源去重比对。"""
        cutoff = (datetime.now() - timedelta(days=days)).isoformat(timespec="seconds")
        with self._conn() as c:
            rows = c.execute(
                "SELECT * FROM events WHERE fetched_at >= ? ORDER BY id", (cutoff,)
            ).fetchall()
        return [self._row_to_event(r) for r in rows]

    def get_events_on_date(self, day: str) -> List[NewsEvent]:
        """取发布日为 day（YYYY-MM-DD）的事件。回填历史时按日查重用：同日才可能判重，
        不必像 get_recent_events 那样拿近 N 天全量去做 O(n²) 比对。"""
        with self._conn() as c:
            rows = c.execute(
                "SELECT * FROM events WHERE substr(publish_time, 1, 10) = ? ORDER BY id", (day,)
            ).fetchall()
        return [self._row_to_event(r) for r in rows]

    def update_novelty(self, pairs):
        """批量回写新颖度 [(event_id, novelty)]（§17 离线计算；不触碰 score）。"""
        with self._conn() as c:
            c.executemany("UPDATE events SET novelty=? WHERE id=?", [(v, i) for i, v in pairs])

    def update_score_v3(self, rows):
        """批量回写评分 v3 [(event_id, 分数, 证据链)]（§19 离线计算；不触碰 v2 的 score）。"""
        with self._conn() as c:
            c.executemany(
                "UPDATE events SET score_v3=?, score_detail_v3=? WHERE id=?",
                [(s, json.dumps(d, ensure_ascii=False) if d else None, i) for i, s, d in rows])

    def update_event_source(self, event_id: int, source: str):
        """跨源判重后补写合并源名（如 "东方财富/财联社"）。"""
        with self._conn() as c:
            c.execute("UPDATE events SET source=? WHERE id=?", (source, event_id))

    @staticmethod
    def _row_to_event(r) -> NewsEvent:
        detail = r["score_detail"] if "score_detail" in r.keys() else None
        codes = r["related_codes"] if "related_codes" in r.keys() else None
        return NewsEvent(
            id=r["id"], title=r["title"], content=r["content"],
            source=r["source"], url=r["url"], publish_time=r["publish_time"],
            fetched_at=r["fetched_at"], score=r["score"],
            score_detail=json.loads(detail) if detail else None,
            related_codes=json.loads(codes) if codes else None,
            novelty=r["novelty"] if "novelty" in r.keys() else None,
        )
