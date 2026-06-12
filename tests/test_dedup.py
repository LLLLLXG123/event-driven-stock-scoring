from securities.dedup import is_duplicate, normalize_title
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
    assert normalize_title("ＧＤＰ增长５％") == normalize_title("GDP增长5%").replace("%", "")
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
