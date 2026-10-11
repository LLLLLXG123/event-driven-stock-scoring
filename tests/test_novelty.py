import math
import random

import pytest

from securities.novelty import (batch_novelty, bigram_set, build_idf, expectation_markers,
                                novelty_reference)


def test_bigram_set_normalizes_and_truncates_content():
    s = bigram_set("央行：降准！", "正文" * 100)
    assert "央行" in s and "降准" in s
    assert not any("：" in b or "！" in b for b in s)          # 标点已去除
    assert bigram_set("ＡＢ", "") == {"ab"}                     # NFKC + 小写
    long = "甲乙" * 100                                         # 正文只取前 120 字
    assert bigram_set("", long) == bigram_set("", long[:120])
    assert bigram_set("", "") == set() and bigram_set("单", None) == set()


def test_build_idf_formula_and_unseen():
    docs = [{"ab", "bc"}, {"ab"}, {"cd"}]
    idf, unseen = build_idf(docs)
    assert idf["ab"] == pytest.approx(math.log(4 / 3) + 1)      # df=2, N=3
    assert idf["cd"] == pytest.approx(math.log(4 / 2) + 1)      # df=1
    assert unseen == pytest.approx(math.log(4) + 1)


def test_novelty_reference_extremes():
    idf, unseen = build_idf([{"国常", "常会"}, {"公司", "季报"}])
    w = lambda b: idf.get(b, unseen)
    a = bigram_set("国常会部署增量政策", "")
    assert novelty_reference(a, [], w) == 1.0                   # 无可比对象 → 全新
    assert novelty_reference(a, [set(a)], w) == pytest.approx(0.0)
    assert novelty_reference(a, [bigram_set("某公司发布三季报", "")], w) == pytest.approx(1.0)
    follow = bigram_set("多部门落实国常会部署的增量政策", "")
    assert 0.0 < novelty_reference(follow, [a], w) < 0.6        # 跟进报道：新颖度低
    assert novelty_reference(set(), [a], w) == 1.0              # 空文本视为无信息


def _ev(i, t, title):
    return (i, t, bigram_set(title, ""))


def test_batch_novelty_window_strictly_earlier_and_5_days():
    items = [
        _ev(1, "2026-07-01 09:00:00", "国常会部署增量政策稳楼市"),
        _ev(2, "2026-07-02 09:00:00", "多部门落实国常会增量政策稳楼市"),   # 跟进
        _ev(3, "2026-07-02 09:00:00", "国常会部署增量政策稳楼市"),         # 与 1 相同，与 2 同时刻
        _ev(4, "2026-07-08 09:00:00", "国常会部署增量政策稳楼市"),         # 距 1/3 超过 5 天，距 2 超过 5 天
        _ev(5, "2026-07-06 09:00:00", "某公司发布三季报"),
    ]
    idf, unseen = build_idf([x[2] for x in items])
    out = batch_novelty(items, idf, unseen, window_days=5)
    assert out[1] == 1.0
    assert out[3] == pytest.approx(0.0)          # 与 1 完全相同（2 同时刻，不算"之前"）
    assert out[2] < 0.6
    assert out[4] == pytest.approx(1.0)          # 7/3 09:00 起的回看里只有 5，无关
    assert out[5] == pytest.approx(1.0)


def test_batch_matches_reference_on_random_corpus():
    """批量（scipy）实现必须与纯 Python 参照定义逐条一致（预注册 §17）。"""
    rng = random.Random(7)
    vocab = "国常会部署政策楼市公司季报降准央行印发规划新能源汽车芯片关税出口"
    items = []
    for i in range(120):
        title = "".join(rng.choice(vocab) for _ in range(rng.randint(4, 14)))
        day, hh, mm = rng.randint(1, 20), rng.randint(0, 23), rng.randint(0, 59)
        items.append(_ev(i, f"2026-07-{day:02d} {hh:02d}:{mm:02d}:00", title))
    idf, unseen = build_idf([x[2] for x in items])
    got = batch_novelty(items, idf, unseen, window_days=5)
    from datetime import datetime, timedelta
    w = lambda b: idf.get(b, unseen)
    for i, t, s in items:
        ti = datetime.fromisoformat(t)
        prior = [s2 for _, t2, s2 in items
                 if ti - timedelta(days=5) <= datetime.fromisoformat(t2) < ti]
        assert got[i] == pytest.approx(novelty_reference(s, prior, w), abs=1e-9)


def test_batch_unparsable_time_gets_none():
    items = [_ev(1, "坏时间", "国常会"), _ev(2, "2026-07-01 09:00:00", "国常会")]
    idf, unseen = build_idf([x[2] for x in items])
    out = batch_novelty(items, idf, unseen)
    assert out[1] is None and out[2] == 1.0


def test_expectation_markers():
    assert expectation_markers("三季度业绩大超预期") == {"超预期"}
    assert expectation_markers("降息如期落地") == {"符合预期"}
    assert expectation_markers("发布征求意见稿") == {"征求意见"}
    assert expectation_markers("某公司公告") == set()


from securities.novelty import nearest_prior


def test_nearest_prior_returns_novelty_and_most_similar_payload():
    """详情展示用：返回 (新颖度, 最相似前文的 payload)；口径与参照定义一致。"""
    cands = [
        ("国常会部署增量政策稳楼市", "", "2026-07-01 09:00:00", "A"),
        ("某公司发布三季报", "", "2026-07-02 08:00:00", "B"),
        ("国常会部署增量政策稳楼市", "", "2026-06-20 09:00:00", "OLD"),   # 超出 5 天
        ("国常会部署增量政策稳楼市", "", "2026-07-02 10:00:00", "LATER"), # 晚于本条
    ]
    idf, unseen = build_idf([bigram_set(t, c) for t, c, _, _ in cands])
    w = lambda b: idf.get(b, unseen)
    nov, nearest = nearest_prior("多部门落实国常会增量政策稳楼市", "", "2026-07-02 09:00:00",
                                 cands, w)
    ref = novelty_reference(bigram_set("多部门落实国常会增量政策稳楼市", ""),
                            [bigram_set(cands[0][0], ""), bigram_set(cands[1][0], "")], w)
    assert nov == pytest.approx(ref) and nov < 0.6
    assert nearest == "A"


def test_nearest_prior_no_candidates_or_bad_time():
    w = lambda b: 1.0
    assert nearest_prior("国常会", "", "2026-07-02 09:00:00", [], w) == (1.0, None)
    assert nearest_prior("国常会", "", "坏时间", [("国常会", "", "2026-07-01 09:00:00", "A")], w) == (None, None)
