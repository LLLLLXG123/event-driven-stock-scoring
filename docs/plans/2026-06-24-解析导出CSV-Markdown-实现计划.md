# 解析结果导出 CSV/Markdown 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 网页上一键把当前筛选后的事件榜单+完整 AI 解析导出成 CSV / Markdown 文件。

**Architecture:** 新建纯函数模块 `securities/export.py`（不依赖 streamlit，比照 `views.py`，可单测），提供 `events_to_csv` / `events_to_markdown`；`app.py` 右栏加两个 `st.download_button`，复用右栏已有的批量解析查询 `analyses_map`。

**Tech Stack:** Python 标准库 `csv` / `io`；Streamlit `download_button`；复用 `securities/views.py` 的 `direction_info`。

## Global Constraints

- TDD：每个纯函数任务先写失败测试→看红→实现→看绿→commit。
- CSV 文本由 `events_to_csv` 返回 `str`；BOM 编码在 app 按钮处用 `.encode("utf-8-sig")`，函数本身不带 BOM。
- 受益/受损标的扁平格式：`名称(代码): 理由`，多项用全角分号 `；` 连接；无 code 时只输出名称；空列表输出空串（CSV）/`—`（Markdown）。
- 数字格式：权重 `{:.1f}`；短/长期分数 `{:+.1f}`；置信度 `{:.0%}`。
- `analyses_map` 类型 `Dict[int, Analysis]`，键为 event_id；事件 id 不在其中即视为未解析。
- 不引入 pandas 到 export 模块。

---

### Task 1: `events_to_csv` 纯函数

**Files:**
- Create: `securities/export.py`
- Test: `tests/test_export.py`

**Interfaces:**
- Consumes: `securities.models.NewsEvent`、`securities.models.Analysis`。
- Produces: `events_to_csv(events: List[NewsEvent], analyses_map: Dict[int, Analysis]) -> str`；模块级常量 `CSV_HEADER: List[str]`（14 列）；辅助 `_fmt_targets(items) -> str`。

- [ ] **Step 1: 写失败测试**

```python
# tests/test_export.py
import csv
import io

from securities.export import CSV_HEADER, events_to_csv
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
    assert len(CSV_HEADER) == 14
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
```

- [ ] **Step 2: 跑测试看红**

Run: `python3 -m pytest tests/test_export.py -q`
Expected: FAIL —`ModuleNotFoundError: No module named 'securities.export'`

- [ ] **Step 3: 实现 `export.py`**

```python
# securities/export.py
"""把事件榜单+AI解析导出成 CSV / Markdown 的纯函数。不依赖 streamlit，可单测。"""
import csv
import io
from datetime import datetime
from typing import Dict, List

from securities.models import Analysis, NewsEvent
from securities.views import direction_info

CSV_HEADER = ["标题", "来源", "发布时间", "权重", "事件类型", "产业链",
              "受益标的", "受损标的", "短期情绪", "长期趋势", "置信度",
              "短期理由", "长期理由", "原文链接"]


def _fmt_targets(items) -> str:
    """[{name,code,reason}] -> "名称(代码): 理由；…"；空列表 -> 空串。"""
    parts = []
    for it in items or []:
        name, code, reason = it.get("name", ""), it.get("code", ""), it.get("reason", "")
        head = f"{name}({code})" if code else name
        parts.append(f"{head}: {reason}" if reason else head)
    return "；".join(parts)


def events_to_csv(events: List[NewsEvent],
                  analyses_map: Dict[int, Analysis]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(CSV_HEADER)
    for e in events:
        a = analyses_map.get(e.id)
        base = [e.title, e.source or "", e.publish_time or "", f"{e.score:.1f}"]
        if a is None:
            w.writerow(base + ["", "", "", "", "", "", "", "", "", e.url or ""])
        else:
            w.writerow(base + [
                a.event_type or "", a.industry_chain or "",
                _fmt_targets(a.beneficiaries), _fmt_targets(a.losers),
                f"{a.short_term_score:+.1f}", f"{a.long_term_score:+.1f}",
                f"{a.confidence:.0%}",
                a.short_term_reason or "", a.long_term_reason or "",
                e.url or "",
            ])
    return buf.getvalue()
```

- [ ] **Step 4: 跑测试看绿**

Run: `python3 -m pytest tests/test_export.py -q`
Expected: PASS（3 个测试）

- [ ] **Step 5: commit**

```bash
git add securities/export.py tests/test_export.py
git commit -m "feat: events_to_csv 导出榜单+解析为 CSV（受益标的扁平化、未解析列留空）

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 2: `events_to_markdown` 纯函数

**Files:**
- Modify: `securities/export.py`（追加函数，复用 `_fmt_targets`、`direction_info`）
- Test: `tests/test_export.py`（追加）

**Interfaces:**
- Consumes: Task 1 的 `_fmt_targets`；`securities.views.direction_info(score, strong) -> (label, css)`。
- Produces: `events_to_markdown(events: List[NewsEvent], analyses_map: Dict[int, Analysis], strong: float = 2.0) -> str`。

- [ ] **Step 1: 写失败测试**

```python
# 追加到 tests/test_export.py
from securities.export import events_to_markdown


def test_markdown_has_section_direction_and_confidence():
    md = events_to_markdown([_ev(1)], {1: _an(1)})
    assert "## 1. 央行降准（权重 8.5）" in md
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
```

- [ ] **Step 2: 跑测试看红**

Run: `python3 -m pytest tests/test_export.py -k markdown -q`
Expected: FAIL —`ImportError: cannot import name 'events_to_markdown'`

- [ ] **Step 3: 实现（追加到 `export.py`）**

```python
def events_to_markdown(events: List[NewsEvent],
                       analyses_map: Dict[int, Analysis],
                       strong: float = 2.0) -> str:
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [f"# 事件导出 · {ts} · 共 {len(events)} 条", ""]
    for i, e in enumerate(events, 1):
        lines.append(f"## {i}. {e.title}（权重 {e.score:.1f}）")
        meta = f"- 来源 {e.source or '—'} · {e.publish_time or '—'}"
        if e.url:
            meta += f" · [原文]({e.url})"
        lines.append(meta)
        a = analyses_map.get(e.id)
        if a is None:
            lines.append("- （未生成深度解析）")
            lines.append("")
            continue
        lines.append(f"- 事件类型 {a.event_type or '—'} ｜ 产业链 {a.industry_chain or '—'}")
        s_label = direction_info(a.short_term_score, strong)[0]
        l_label = direction_info(a.long_term_score, strong)[0]
        lines.append(f"- 短期 {a.short_term_score:+.1f}（{s_label}）｜ "
                     f"长期 {a.long_term_score:+.1f}（{l_label}）｜ "
                     f"置信度 {a.confidence:.0%}")
        lines.append(f"- 受益 {_fmt_targets(a.beneficiaries) or '—'}")
        lines.append(f"- 受损 {_fmt_targets(a.losers) or '—'}")
        lines.append(f"- 短期理由 {a.short_term_reason or '—'}｜ 长期理由 {a.long_term_reason or '—'}")
        lines.append("")
    return "\n".join(lines)
```

- [ ] **Step 4: 跑测试看绿**

Run: `python3 -m pytest tests/test_export.py -q`
Expected: PASS（6 个测试）

- [ ] **Step 5: commit**

```bash
git add securities/export.py tests/test_export.py
git commit -m "feat: events_to_markdown 导出每条小节式 Markdown（方向标注、未解析提示、无 url 省略原文）

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 3: app.py 接线两个下载按钮 + 文档收尾

**Files:**
- Modify: `app.py`（import + 右栏 col_stats 加 download_button）
- Modify: `docs/2026-06-10-使用说明与优化方向.md`（路线图勾掉「解析结果导出」）

**Interfaces:**
- Consumes: `events_to_csv`、`events_to_markdown`；app 内已有 `filtered`、`analyses_map`、`DIRECTION_STRONG`。
- Produces: 无（终端任务，Streamlit 壳靠人工走查）。

- [ ] **Step 1: 改 import**（`app.py` 顶部）

把 `from datetime import date` 改为：

```python
from datetime import date, datetime
```

在 `from securities.theme import build_theme_css` 下一行加：

```python
from securities.export import events_to_csv, events_to_markdown
```

- [ ] **Step 2: 右栏加下载按钮**

在 `app.py` 的 `with col_stats:` 块内，定位到这两行之后：

```python
    analyses = [analyses_map[e.id] for e in filtered if e.id in analyses_map]
```

紧接其后插入：

```python
    if filtered:
        ts = datetime.now().strftime("%Y%m%d_%H%M")
        st.download_button(
            "导出 CSV", data=events_to_csv(filtered, analyses_map).encode("utf-8-sig"),
            file_name=f"事件导出_{ts}.csv", mime="text/csv",
            use_container_width=True)
        st.download_button(
            "导出 Markdown",
            data=events_to_markdown(filtered, analyses_map, DIRECTION_STRONG).encode("utf-8"),
            file_name=f"事件导出_{ts}.md", mime="text/markdown",
            use_container_width=True)
```

- [ ] **Step 3: 编译 + 跑全量测试**

Run: `python3 -m py_compile app.py && python3 -m pytest -q`
Expected: compile 无输出；全部测试 PASS（含新增 6 个 export 测试）

- [ ] **Step 4: 文档勾掉路线图项**

在 `docs/2026-06-10-使用说明与优化方向.md` 的「近期」区，把：

```
- **解析结果导出**：一键导出 CSV / Markdown，方便贴进交易笔记。
```

改为：

```
- ✅ 已完成（2026-06-24）：**解析结果导出**：右栏「导出 CSV / 导出 Markdown」按钮，按当前筛选导出榜单+完整解析；CSV 用 utf-8-sig 防 Excel 中文乱码。
```

- [ ] **Step 5: 人工走查（用户在 Windows 侧）**

`streamlit run app.py` → 筛选若干事件 → 点「导出 CSV」「导出 Markdown」→ 确认：下载文件内容正确、Excel 打开 CSS 中文不乱码、Markdown 贴 Obsidian 排版顺眼、未解析事件标注正确。

- [ ] **Step 6: commit**

```bash
git add app.py "docs/2026-06-10-使用说明与优化方向.md"
git commit -m "feat: 右栏导出 CSV/Markdown 下载按钮，按当前筛选导出榜单+解析

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Self-Review

- **Spec 覆盖**：导出范围(filtered)=Task3 用 `filtered`✓；CSV 14 列+utf-8-sig=Task1+Task3✓；Markdown 小节式+方向标注+未解析提示=Task2✓；download_button 触发=Task3✓；测试=Task1/2✓。
- **占位符**：无 TBD/TODO，每步含完整代码与命令。
- **类型一致**：`events_to_csv(events, analyses_map)`、`events_to_markdown(events, analyses_map, strong)`、`_fmt_targets`、`CSV_HEADER`、`direction_info(score, strong)` 全计划一致。
- **范围**：单模块+单接线，适合一个计划。
