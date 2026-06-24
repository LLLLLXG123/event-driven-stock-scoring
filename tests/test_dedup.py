from securities.dedup import is_duplicate, normalize_title, dedup_events, merge_source
from securities.models import NewsEvent


def ev(title, source="东方财富", url="u", publish_time="2026-06-12 09:00:00", id=None):
    return NewsEvent(id=id, title=title, content="", source=source, url=url,
                     publish_time=publish_time, fetched_at="2026-06-12T10:00:00")


def test_normalize_title_strips_punct_space_and_case():
    # 小数点 "." 属于 ASCII 标点区段 !-/（0x21-0x2F），会被剔除
    # 笔误修正：期望值为 "央行全面降准05个百分点"（小数点被剔除）
    assert normalize_title("央行：全面降准 0.5 个百分点！") == "央行全面降准05个百分点"
    assert normalize_title("LPR 下调") == normalize_title("lpr下调")


def test_normalize_title_fullwidth_to_halfwidth():
    # 全角数字/字母经 NFKC 归一后与半角一致；百分号属标点被剔除
    assert normalize_title("ＧＤＰ增长５％") == "gdp增长5"


def test_is_duplicate_exact_normalized_title():
    a = ev("央行宣布全面降准0.5个百分点")
    b = ev("央行宣布全面降准 0.5 个百分点！", publish_time="2026-06-11 08:00:00")
    assert is_duplicate(a, b)   # 精确归一匹配不要求同日


def test_is_duplicate_similar_same_day():
    a = ev("国常会审议通过美丽中国建设规划")
    b = ev('国常会审议通过《美丽中国建设“十五五”规划》')
    assert is_duplicate(a, b)


def test_is_duplicate_sim_threshold_param():
    # 相似度阈值可由调用方（最终来自 config）指定：放宽则判重，收紧则不判
    a = ev("国常会审议通过美丽中国建设规划")
    b = ev('国常会审议通过《美丽中国建设"十五五"规划》')
    assert is_duplicate(a, b, sim_threshold=0.5)
    assert not is_duplicate(a, b, sim_threshold=0.99)


def test_dedup_events_uses_sim_threshold():
    # dedup_events 把阈值下传给 is_duplicate：收紧到 0.99 后两条不再合并
    a = ev("国常会审议通过美丽中国建设规划")
    b = ev('国常会审议通过《美丽中国建设"十五五"规划》')
    kept, _ = dedup_events([a, b], [], sim_threshold=0.99)
    assert len(kept) == 2


def test_is_duplicate_similar_but_different_day_is_not_dup():
    a = ev("央行宣布降准释放长期资金", publish_time="2026-06-11 09:00:00")
    b = ev("央行宣布降准释放长期资金约万亿", publish_time="2026-06-12 09:00:00")
    assert not is_duplicate(a, b)


def test_is_duplicate_unrelated_titles():
    assert not is_duplicate(ev("央行降准"), ev("某公司中标光伏项目"))


def test_is_duplicate_bad_publish_time_only_exact_path():
    a = ev("国常会审议通过美丽中国建设规划", publish_time="坏数据")
    b = ev('国常会审议通过《美丽中国建设"十五五"规划》')
    assert not is_duplicate(a, b)   # 日期无法辨认 → 不走相似度，只认精确匹配


def test_merge_source_appends_without_repeat():
    assert merge_source("东方财富", "财联社") == "东方财富/财联社"
    assert merge_source("东方财富/财联社", "财联社") == "东方财富/财联社"
    assert merge_source("", "新浪财经") == "新浪财经"


def test_dedup_within_batch_keeps_earliest_and_merges_source():
    early = ev("央行宣布全面降准0.5个百分点", source="财联社",
               publish_time="2026-06-12 09:00:00", url="u1")
    late = ev("央行宣布全面降准 0.5 个百分点！", source="东方财富",
              publish_time="2026-06-12 09:05:00", url="u2")
    kept, updates = dedup_events([late, early], existing=[])
    assert len(kept) == 1
    assert kept[0].url == "u1"                      # 保留发布更早的
    assert kept[0].source == "财联社/东方财富"       # 保留者源名在前
    assert updates == []


def test_dedup_against_existing_drops_new_and_reports_update():
    stored = ev('国常会审议通过《美丽中国建设"十五五"规划》',
                source="东方财富", id=42)
    new = ev("国常会审议通过美丽中国建设规划", source="财联社", url="u9")
    kept, updates = dedup_events([new], existing=[stored])
    assert kept == []                               # 与库内重复：保留库内条目
    assert updates == [(42, "东方财富/财联社")]


def test_dedup_against_existing_same_source_no_update():
    stored = ev("央行降准", source="东方财富", id=7)
    kept, updates = dedup_events([ev("央行降准", source="东方财富")],
                                 existing=[stored])
    assert kept == [] and updates == []


def test_dedup_distinct_events_all_kept():
    a, b = ev("央行降准", url="u1"), ev("某公司中标光伏项目", url="u2")
    kept, updates = dedup_events([a, b], existing=[])
    assert kept == [a, b] and updates == []


def test_dedup_three_way_within_batch_accumulates_sources():
    # 三条同事件乱序到达：保留发布最早的 09:00（财联社），三家源名全部累计
    a = ev("央行宣布全面降准0.5个百分点", source="新浪财经",
           publish_time="2026-06-12 09:10:00", url="u3")
    b = ev("央行宣布全面降准 0.5 个百分点！", source="东方财富",
           publish_time="2026-06-12 09:05:00", url="u2")
    c = ev("央行宣布全面降准0.5个百分点。", source="财联社",
           publish_time="2026-06-12 09:00:00", url="u1")
    kept, updates = dedup_events([a, b, c], existing=[])
    assert len(kept) == 1
    assert kept[0].url == "u1"
    assert set(kept[0].source.split("/")) == {"财联社", "东方财富", "新浪财经"}
    assert updates == []


def test_merge_source_none_inputs():
    assert merge_source(None, "新浪财经") == "新浪财经"
    assert merge_source(None, None) == ""
