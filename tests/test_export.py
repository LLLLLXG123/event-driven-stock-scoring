import csv
import io

from securities.export import CSV_HEADER, events_to_csv, events_to_markdown
from securities.models import Analysis, NewsEvent


def _ev(eid, title="央行降准", score=8.5):
    return NewsEvent(id=eid, title=title, content="正文", source="东方财富/财联社",
                     url="http://x", publish_time="2026-06-08T09:00:00",
                     fetched_at="2026-06-08T10:00:00", score=score)


def _an(eid):
    return Analysis(
        event_id=eid, event_type="货币政策", industry_chain="银行→地产",
        beneficiaries=[{"name": "招行", "code": "600036", "reason": "息差扩大"},
                       {"name": "平安", "code": "", "reason": ""}],
        losers=[], short_term_score=3.0, long_term_score=-2.0,
        confidence=0.6, raw_llm="{}", created_at="2026-06-08T10:05:00",
        short_term_reason="流动性宽松", long_term_reason="影响有限")


def test_csv_has_header_and_one_row_per_event():
    rows = list(csv.reader(io.StringIO(events_to_csv([_ev(1), _ev(2)], {}))))
    assert rows[0] == CSV_HEADER
    assert len(CSV_HEADER) == 15
    assert len(rows) == 3            # 表头 + 2 行


def test_csv_contains_analysis_fields_and_flattened_targets():
    text = events_to_csv([_ev(1)], {1: _an(1)})
    row = list(csv.reader(io.StringIO(text)))[1]
    d = dict(zip(CSV_HEADER, row))
    assert d["事件类型"] == "货币政策"
    assert d["受益标的"] == "招行(600036): 息差扩大；平安"   # 无 code/理由的退化形态
    assert d["短期情绪"] == "+3.0" and d["长期趋势"] == "-2.0"
    assert d["置信度"] == "60%"
    assert d["原文链接"] == "http://x"


def test_csv_unanalyzed_event_has_empty_analysis_cols():
    row = list(csv.reader(io.StringIO(events_to_csv([_ev(1)], {}))))[1]
    d = dict(zip(CSV_HEADER, row))
    assert d["标题"] == "央行降准" and d["权重"] == "8.5"
    assert d["事件类型"] == "" and d["受益标的"] == "" and d["短期情绪"] == ""


def test_markdown_has_section_direction_and_confidence():
    md = events_to_markdown([_ev(1)], {1: _an(1)})
    assert "## 1. 央行降准（显著性 重大 · 权重 8.5）" in md
    assert "短期 +3.0（偏利好）" in md       # 3.0 >= strong(2)
    assert "长期 -2.0（偏利空）" in md       # -2.0 <= -strong
    assert "置信度 60%" in md
    assert "受益 招行(600036): 息差扩大；平安" in md
    assert "[原文](http://x)" in md


def test_markdown_unanalyzed_event_marks_no_analysis():
    md = events_to_markdown([_ev(1)], {})
    assert "（未生成深度解析）" in md
    assert "事件类型" not in md             # 不输出解析行


def test_markdown_omits_link_when_no_url():
    e = NewsEvent(id=1, title="无链接", content="", source="新浪",
                  url="", publish_time="2026-06-08T09:00:00",
                  fetched_at="t", score=3.0)
    md = events_to_markdown([e], {})
    assert "[原文]" not in md


def test_csv_tier_column_uses_base_score_and_thresholds():
    """档位按重要性原分判定（时效衰减后的权重低也仍是重大），阈值可注入。"""
    e = _ev(1, score=2.0)
    e.score_detail = {"_timeliness": {"base": 7.0, "freshness": 0.29}}
    d = dict(zip(CSV_HEADER, list(csv.reader(io.StringIO(events_to_csv([e], {}))))[1]))
    assert d["权重"] == "2.0" and d["显著性档位"] == "重大"
    th = {"major": 9.0, "notable": 5.0}
    d = dict(zip(CSV_HEADER, list(csv.reader(io.StringIO(
        events_to_csv([e], {}, tier_thresholds=th))))[1]))
    assert d["显著性档位"] == "值得关注"


def test_markdown_tier_label_for_ordinary_event():
    md = events_to_markdown([_ev(1, score=1.2)], {})
    assert "## 1. 央行降准（显著性 一般 · 权重 1.2）" in md
