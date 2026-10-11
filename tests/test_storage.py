from securities.models import NewsEvent, Analysis
from securities.storage import Storage


def make_event(title="央行降准"):
    return NewsEvent(
        title=title, content="正文", source="东方财富", url="http://x",
        publish_time="2026-06-08T09:00:00", fetched_at="2026-06-08T10:00:00",
        score=5.0,
    )


def test_save_and_get_events_roundtrip(tmp_path):
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    db.save_events([make_event("A"), make_event("B")])
    events = db.get_events()
    assert len(events) == 2
    assert events[0].id is not None
    assert {e.title for e in events} == {"A", "B"}


def test_save_events_dedupes_by_url_and_title(tmp_path):
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    db.save_events([make_event("A")])
    db.save_events([make_event("A")])   # 同 title+url，应去重
    assert len(db.get_events()) == 1


def test_save_and_get_analysis(tmp_path):
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    db.save_events([make_event("A")])
    eid = db.get_events()[0].id
    assert eid is not None
    a = Analysis(
        event_id=eid, event_type="货币政策", industry_chain="银行→地产",
        beneficiaries=[{"name": "X", "code": "600000", "reason": "息差"}],
        losers=[], short_term_score=3.0, long_term_score=2.0,
        confidence=0.6, raw_llm="{}", created_at="2026-06-08T10:05:00",
    )
    db.save_analysis(a)
    got = db.get_analysis_for_event(eid)
    assert got is not None
    assert got.event_type == "货币政策"
    assert got.beneficiaries[0]["code"] == "600000"


def test_score_detail_roundtrip(tmp_path):
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    e = NewsEvent(title="国务院印发规划", content="", source="东方财富", url="u1",
                  publish_time="t", fetched_at="t2", score=9.0,
                  score_detail={"entity_level": {"label": "主体层级", "word": "国务院",
                                                 "tier": "国家核心", "where": "标题",
                                                 "sub_score": 3.0}})
    db.save_events([e])
    got = db.get_events()[0]
    assert got.score_detail is not None
    assert got.score_detail["entity_level"]["word"] == "国务院"


def test_score_detail_none_ok(tmp_path):
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    e = NewsEvent(title="无命中", content="", source="东方财富", url="u2",
                  publish_time="t", fetched_at="t2")
    db.save_events([e])
    assert db.get_events()[0].score_detail is None


def test_init_db_migrates_old_schema(tmp_path):
    """旧库（无 score_detail 列）再次 init_db 后可正常读写。"""
    import sqlite3
    p = str(tmp_path / "old.db")
    conn = sqlite3.connect(p)
    conn.execute("""CREATE TABLE events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT, content TEXT, source TEXT, url TEXT,
        publish_time TEXT, fetched_at TEXT, score REAL,
        UNIQUE(title, url))""")
    conn.commit()
    conn.close()
    db = Storage(p)
    db.init_db()
    db.save_events([NewsEvent(title="迁移测试", content="", source="东方财富",
                              url="u3", publish_time="t", fetched_at="t2")])
    got = db.get_events()[0]
    assert got.title == "迁移测试"
    assert got.score_detail is None  # 新列已补上且可读


def test_analysis_reasons_roundtrip(tmp_path):
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    a = Analysis(event_id=1, event_type="货币政策", industry_chain="A→B",
                 beneficiaries=[], losers=[], short_term_score=3.0,
                 long_term_score=1.0, confidence=0.8, raw_llm="{}",
                 created_at="2026-06-12T10:00:00",
                 short_term_reason="流动性宽松", long_term_reason="影响有限")
    db.save_analysis(a)
    got = db.get_analysis_for_event(1)
    assert got is not None
    assert got.short_term_reason == "流动性宽松"
    assert got.long_term_reason == "影响有限"


def test_get_analyzed_ids(tmp_path):
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    db.save_events([make_event("A"), make_event("B")])
    ids = [e.id for e in db.get_events() if e.id is not None]
    assert len(ids) == 2
    a = Analysis(
        event_id=ids[0], event_type="货币政策", industry_chain="银行",
        beneficiaries=[], losers=[], short_term_score=1.0, long_term_score=1.0,
        confidence=0.5, raw_llm="{}", created_at="2026-06-12T10:00:00",
    )
    db.save_analysis(a)
    assert db.get_analyzed_ids() == {ids[0]}


def test_get_analyzed_ids_empty(tmp_path):
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    assert db.get_analyzed_ids() == set()


def test_storage_wal_enabled(tmp_path):
    """init_db 后库应处于 WAL 模式（多读单写并发，缓解 database is locked）。"""
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    with db._conn() as c:
        mode = c.execute("PRAGMA journal_mode").fetchone()[0]
    assert mode.lower() == "wal"


def test_storage_busy_timeout_set(tmp_path):
    """每条连接都应带 busy_timeout=3000，写冲突时等待而非立即报错。"""
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    with db._conn() as c:
        timeout = c.execute("PRAGMA busy_timeout").fetchone()[0]
    assert timeout == 3000


def test_get_analyses_for_events_batch(tmp_path):
    """一次查询拿到多个事件的解析，替代右栏逐事件 N+1。"""
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    db.save_events([make_event("A"), make_event("B"), make_event("C")])
    ids = [e.id for e in db.get_events() if e.id is not None]
    assert len(ids) == 3
    for eid in ids[:2]:  # 只给前两条建解析
        db.save_analysis(Analysis(
            event_id=eid, event_type="货币政策", industry_chain="银行",
            beneficiaries=[{"name": "X", "code": "600000", "reason": "息差"}],
            losers=[], short_term_score=1.0, long_term_score=1.0,
            confidence=0.5, raw_llm="{}", created_at="2026-06-12T10:00:00",
        ))
    result = db.get_analyses_for_events(ids)
    assert set(result.keys()) == set(ids[:2])      # 无解析的第三条不在结果里
    assert result[ids[0]].event_id == ids[0]
    assert result[ids[0]].beneficiaries[0]["code"] == "600000"


def test_get_analyses_for_events_empty_ids(tmp_path):
    """传空 id 列表应返回空字典，且不报错。"""
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    assert db.get_analyses_for_events([]) == {}


from datetime import datetime, timedelta


def test_get_recent_events_filters_by_fetched_at(tmp_path):
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    now = datetime.now().isoformat(timespec="seconds")
    old = (datetime.now() - timedelta(days=10)).isoformat(timespec="seconds")
    e_new = make_event("新事件")
    e_new.fetched_at = now
    e_old = make_event("旧事件")
    e_old.fetched_at = old
    db.save_events([e_new, e_old])
    recent = db.get_recent_events(days=3)
    assert [e.title for e in recent] == ["新事件"]


def test_update_event_source(tmp_path):
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    db.save_events([make_event("A")])
    eid = db.get_events()[0].id
    assert eid is not None
    db.update_event_source(eid, "东方财富/财联社")
    assert db.get_events()[0].source == "东方财富/财联社"


def test_get_events_returns_all_when_no_limit(tmp_path):
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    db.save_events([make_event("A"), make_event("B"), make_event("C")])
    assert len(db.get_events()) == 3          # 默认无上限：全量返回


def test_get_events_respects_limit(tmp_path):
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    db.save_events([make_event("A"), make_event("B"), make_event("C")])
    assert len(db.get_events(limit=2)) == 2   # 给值仍限量


def test_init_db_creates_score_index(tmp_path):
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    with db._conn() as c:
        names = [r[1] for r in c.execute("PRAGMA index_list('events')").fetchall()]
    assert "idx_events_score_pub" in names


def test_related_codes_roundtrip(tmp_path):
    """东财快讯的发布方关联股票代码入库可读回（理论修订稿 R3：个股层映射）。"""
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    e = make_event("A")
    e.related_codes = ["1.600519", "0.000858"]
    db.save_events([e, make_event("B")])
    got = {x.title: x for x in db.get_events()}
    assert got["A"].related_codes == ["1.600519", "0.000858"]
    assert got["B"].related_codes is None


def test_get_events_on_date(tmp_path):
    """按发布日取事件，供回填时同日查重（避免对全库做 O(n²) 比对）。"""
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    a, b = make_event("A"), make_event("B")
    a.publish_time, b.publish_time = "2026-07-08 09:00:00", "2026-07-09 09:00:00"
    db.save_events([a, b])
    assert [e.title for e in db.get_events_on_date("2026-07-08")] == ["A"]
    assert db.get_events_on_date("2026-07-10") == []


def test_update_novelty_roundtrip(tmp_path):
    """新颖度离线批算后回写（§17）；未计算的为 None，不影响 score。"""
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    db.save_events([make_event("A"), make_event("B")])
    ids = {e.title: e.id for e in db.get_events()}
    db.update_novelty([(ids["A"], 0.25)])
    got = {e.title: e for e in db.get_events()}
    assert got["A"].novelty == 0.25 and got["B"].novelty is None
    assert got["A"].score == 5.0


def test_update_score_v3_keeps_v2_score(tmp_path):
    """v3 另存新列，不触碰 v2 的 score / score_detail（冻结约定 §16、§19）。"""
    import json
    import sqlite3
    db = Storage(str(tmp_path / "t.db"))
    db.init_db()
    db.save_events([make_event("A")])
    eid = db.get_events()[0].id
    db.update_score_v3([(eid, 7.5, {"action_strength": {"tier": "已发生事实"}})])
    row = sqlite3.connect(str(tmp_path / "t.db")).execute(
        "select score, score_v3, score_detail_v3 from events where id=?", (eid,)).fetchone()
    assert row[0] == 5.0 and row[1] == 7.5
    assert json.loads(row[2])["action_strength"]["tier"] == "已发生事实"
