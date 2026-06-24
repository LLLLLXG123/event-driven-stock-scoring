# 解析结果导出 CSV / Markdown — 设计（2026-06-24）

> 缘起：路线图「近期·小改动价值高」一项——一键把当前榜单/解析导出成文件，方便贴进交易笔记或 Obsidian。
> 本轮约定：先 spec、后按 TDD 实现（先红→实现→绿→commit）。

## 一、目标与范围

- **导出范围**：当前左栏筛选后的事件列表（所见即所得，跟随 keyword/权重/来源/日期筛选）。
- **格式**：CSV 与 Markdown 两种，各一个网页下载按钮。
- **详细程度**：榜单字段 + 完整 AI 解析（已解析事件才有解析列；未解析事件解析列留空/标注）。
- **触发**：app.py 内 `st.download_button`，点击直接下载，不回命令行。

**不在本轮**：导出全部/仅已解析的切换、PDF/Excel 原生格式、命令行批量导出、自定义列。

## 二、架构与接口

新建纯函数模块 `securities/export.py`（不依赖 streamlit，比照 `views.py`，可单测）：

```python
def events_to_csv(events: List[NewsEvent],
                  analyses_map: Dict[int, Analysis]) -> str:
    """一行一事件的 CSV 文本（含表头）。"""

def events_to_markdown(events: List[NewsEvent],
                       analyses_map: Dict[int, Analysis],
                       strong: float = 2.0) -> str:
    """每条一个小节的 Markdown 文本。strong 用于方向标注（复用 views.direction_info）。"""
```

- 入参 `events` 为筛选后的列表；`analyses_map` 为 `{event_id: Analysis}`，复用 app 右栏已做的批量查询 `Storage.get_analyses_for_events(...)`，不额外查库。
- `analyses_map` 只含已解析事件；某事件 `id` 不在其中即视为未解析。

## 三、CSV 形态

- 用标准库 `csv` 模块（`io.StringIO` + `csv.writer`），不引 pandas。
- 列顺序：
  `标题, 来源, 发布时间, 权重, 事件类型, 产业链, 受益标的, 受损标的, 短期情绪, 长期趋势, 置信度, 短期理由, 长期理由, 原文链接`
- 编码：调用方（app）在生成 download 数据时用 **`utf-8-sig`**（带 BOM），保证 Windows 下 Excel 双击打开中文不乱码。`events_to_csv` 返回 str，编码在按钮处用 `.encode("utf-8-sig")`。
- 受益/受损标的（`List[{name, code, reason}]`）扁平成一格字符串：`名称(代码): 理由；名称(代码): 理由`；空列表输出空串。
- 未解析事件：标题/来源/发布时间/权重/原文链接照常，其余解析列为空串。
- 权重保留一位小数；短期情绪/长期趋势输出带符号一位小数（如 `+3.0`、`-2.0`）；置信度输出百分比整数（如 `60%`）。

## 四、Markdown 形态

紧凑排版（按 Obsidian 习惯，不堆空行），首行总览标题，每条一个 `##` 小节：

```
# 事件导出 · 2026-06-24 14:30 · 共 N 条

## 1. 央行宣布全面降准（权重 8.5）
- 来源 东方财富/财联社 · 2026-06-08 09:00 · [原文](http://…)
- 事件类型 货币政策 ｜ 产业链 银行→地产
- 短期 +3.0（偏利好）｜ 长期 +2.0（偏利好）｜ 置信度 60%
- 受益 X(600000) 息差扩大；…
- 受损 —
- 短期理由 …｜ 长期理由 …
```

- 顺序号按 `events` 顺序（即榜单权重序）。
- 方向标注文字（偏利好/偏利空/中性、影响有限）由 `views.direction_info(score, strong)` 给出，实际返回「中性/影响有限」。
- 无原文链接时省略 `· [原文](…)` 段。
- 受益/受损为空列表输出 `—`。
- **未解析事件**：只输出标题行 + 来源/时间/原文行，再加一行 `- （未生成深度解析）`，不输出解析相关行。

## 五、app.py 接线

- 在左栏筛选区下方（或右栏概览处）放两个 `st.download_button`：
  - CSV：`data=events_to_csv(filtered, analyses_map).encode("utf-8-sig")`，`file_name=f"事件导出_{ts}.csv"`，`mime="text/csv"`。
  - Markdown：`data=events_to_markdown(filtered, analyses_map, DIRECTION_STRONG).encode("utf-8")`，`file_name=f"事件导出_{ts}.md"`，`mime="text/markdown"`。
- `ts` 为 `datetime.now().strftime("%Y%m%d_%H%M")`。
- `analyses_map`：右栏现有的批量查询只覆盖「已解析的 filtered 事件」，导出正好用这一份；若按钮位置在右栏计算之前，则在按钮处单独调一次 `db.get_analyses_for_events([e.id for e in filtered if e.id in analyzed_ids])`。
- `filtered` 为空时：不渲染按钮（或 `disabled=True`），避免导出空文件。

## 六、测试（TDD，新增 `tests/test_export.py`）

先写失败测试，后实现：

- `test_csv_has_header_and_one_row_per_event`：表头 14 列、数据行数 = 事件数。
- `test_csv_contains_chinese_and_analysis_fields`：已解析事件的事件类型/受益标的扁平串/置信度百分比正确出现。
- `test_csv_unanalyzed_event_has_empty_analysis_cols`：未解析事件解析列为空串、基础列照常。
- `test_csv_beneficiaries_flattened`：`名称(代码): 理由` 格式与多项分隔符正确。
- `test_markdown_has_event_sections_and_direction_label`：含 `## 1.`、方向标注文字、置信度。
- `test_markdown_unanalyzed_event_marks_no_analysis`：未解析事件出现「（未生成深度解析）」且不含解析行。
- `test_markdown_omits_link_when_no_url`：无 url 时不含 `[原文]`。

app 侧 download_button 属 Streamlit 壳，靠测试绿 + 人工走查。

## 七、产出与顺序

1. 本 spec 提交。
2. 写实现计划（writing-plans）。
3. 按 TDD：先红→实现 `export.py`→绿→app 接线→commit。
4. 收尾：更新使用说明路线图，勾掉「解析结果导出」。
