import streamlit as st

from securities.storage import Storage

st.set_page_config(page_title="事件驱动选股", layout="wide")
db = Storage("securities.db")
db.init_db()

# ---------- 全局样式：统一色板，集中管理 ----------
THEME_CSS = """
<style>
/* 内容区收窄为阅读栏：限制最大宽度并水平居中，避免长条框横贯全屏 */
div[data-testid="stMainBlockContainer"], .main .block-container {
    max-width: 920px;
    margin: 0 auto;
}
/* 事件卡片头：未展开 = 白底细灰框；展开(primary) = 浅蓝底 + 左侧4px蓝线 */
div.stButton { margin-top: 14px; }
div.stButton > button {
    text-align: left;
    justify-content: flex-start;
    border-radius: 8px;
    font-weight: 500;
    color: #202124;
    padding: 0.7rem 1.1rem;
}
/* 标题文字：左对齐（覆盖内层容器的居中）+ 放大字号 */
div.stButton > button div[data-testid="stMarkdownContainer"] {
    width: 100%;
    text-align: left;
}
div.stButton > button p {
    text-align: left;
    font-size: 1.05rem;
}
/* 卡片下方的来源/时间元信息：稍放大，并与下一张卡片拉开距离 */
div[data-testid="stCaptionContainer"] p { font-size: 0.85rem; }
div.stButton > button[kind="secondary"] {
    background: #FFFFFF;
    border: 1px solid #DADCE0;
}
div.stButton > button[kind="secondary"]:hover {
    border-color: #1A73E8;
    color: #1A73E8;
}
div.stButton > button[kind="primary"] {
    background: #F0F4FA;
    border: 1px solid #D2E3FC;
    border-left: 4px solid #1A73E8;
    color: #1A73E8;
}
div.stButton > button[kind="primary"]:hover,
div.stButton > button[kind="primary"]:active,
div.stButton > button[kind="primary"]:focus:not(:active) {
    background: #F0F4FA;
    border: 1px solid #D2E3FC;
    border-left: 4px solid #1A73E8;
    color: #1A73E8;
}
/* 三个紧凑指标卡片 */
.metric-row { display: flex; gap: 12px; margin: 4px 0 16px 0; }
.metric-card {
    flex: 1;
    background: #FFFFFF;
    border: 1px solid #DADCE0;
    border-radius: 8px;
    padding: 14px 16px;
}
.metric-card .label { font-size: 0.8rem; color: #5F6368; }
.metric-card .value { font-size: 1.6rem; font-weight: 700; margin: 2px 0; color: #202124; }
.metric-card .value.pos { color: #1A73E8; }
.metric-card .value.neg { color: #D93025; }
.metric-card .value.neu { color: #5F6368; }
.metric-card .tag  { font-size: 0.78rem; color: #5F6368; }
.metric-card .hint { font-size: 0.72rem; color: #9AA0A6; margin-top: 6px; }
</style>
"""
st.markdown(THEME_CSS, unsafe_allow_html=True)


# ---------- 小工具 ----------
def direction_info(score: float):
    """把 -5~+5 的分数翻译成 (文字标注, CSS 类名)。"""
    if score >= 2:
        return "偏利好", "pos"
    if score <= -2:
        return "偏利空", "neg"
    return "中性/影响有限", "neu"


def metric_cards_html(analysis) -> str:
    """三个紧凑指标卡片：大号数字着色 + 方向标注 + 浅灰说明。"""
    s_label, s_cls = direction_info(analysis.short_term_score)
    l_label, l_cls = direction_info(analysis.long_term_score)
    conf = min(max(analysis.confidence, 0.0), 1.0)
    s_hint = analysis.short_term_reason or "未来约 1–5 个交易日，-5 ~ +5"
    l_hint = analysis.long_term_reason or "行业/公司基本面与中长期趋势，-5 ~ +5"
    return f"""
<div class="metric-row">
  <div class="metric-card">
    <div class="label">短期情绪</div>
    <div class="value {s_cls}">{analysis.short_term_score:+.1f}</div>
    <div class="tag">{s_label}</div>
    <div class="hint">{s_hint}</div>
  </div>
  <div class="metric-card">
    <div class="label">长期趋势</div>
    <div class="value {l_cls}">{analysis.long_term_score:+.1f}</div>
    <div class="tag">{l_label}</div>
    <div class="hint">{l_hint}</div>
  </div>
  <div class="metric-card">
    <div class="label">置信度</div>
    <div class="value">{conf:.0%}</div>
    <div class="tag">模型判断把握程度</div>
    <div class="hint">0% ~ 100%，越高逻辑越确定</div>
  </div>
</div>"""


def cn_table(rows):
    """把 [{'name','code','reason'}] 的英文键换成中文列名，表格更易读。"""
    return [
        {
            "名称": r.get("name", ""),
            "代码": r.get("code", ""),
            "影响逻辑": r.get("reason", ""),
        }
        for r in rows
    ]


def toggle_event(event_id):
    """严格单开：再点当前条收起，点其他条切换。"""
    if st.session_state.expanded_id == event_id:
        st.session_state.expanded_id = None
    else:
        st.session_state.expanded_id = event_id


def render_detail(event, container):
    """在卡片下方的容器里渲染事件详情。"""
    with container:
        top = f"{event.source} · {event.publish_time} · 权重 {event.score:.1f}"
        if event.url:
            top += f" · [查看原文 ↗]({event.url})"
        st.markdown(top)
        if event.score_detail:
            basis = "；".join(
                f"{v['label']}·{v['tier']}（{v['word']}）"
                for v in event.score_detail.values())
            st.caption(f"评分依据：{basis}")
        with st.expander("新闻原文", expanded=False):
            st.write(event.content)

        analysis = db.get_analysis_for_event(event.id)
        if analysis is None:
            st.caption("该事件不在 Top N，暂未生成深度解析。"
                       "可在 `config/scoring.yaml` 调大 `top_n` 后重跑流水线。")
            return

        st.markdown(metric_cards_html(analysis), unsafe_allow_html=True)

        d1, d2 = st.columns(2)
        with d1:
            st.markdown("**事件类型**")
            st.write(analysis.event_type or "—")
        with d2:
            st.markdown("**受影响产业链**")
            st.write(analysis.industry_chain or "—")

        st.markdown("**受益标的**")
        if analysis.beneficiaries:
            st.table(cn_table(analysis.beneficiaries))
        else:
            st.write("—")

        st.markdown("**受损标的**")
        if analysis.losers:
            st.table(cn_table(analysis.losers))
        else:
            st.write("—")


# ---------- 顶部栏：左上角说明气泡 + 标题 ----------
with st.popover("说明"):
    st.markdown(
        "- **权重**：事件重要性 0~10 分，由主体层级、动作强度、事件类型、"
        "影响范围四个维度加权而得（词库见 `config/knowledge_base.yaml`）。\n"
        "- **短期情绪**：对未来约 1–5 个交易日情绪面的影响，-5（利空）~ +5（利好）。\n"
        "- **长期趋势**：对基本面/趋势的影响，-5 ~ +5。\n"
        "- **置信度**：模型对本次判断的把握，0%~100%。\n"
        "- 只有榜单 **Top N** 事件会调用 AI 生成深度解析。"
    )
    st.caption("更新数据：命令行运行 `python -m securities.pipeline`，再刷新本页。")

st.title("事件驱动股票影响分析")
st.caption("仅供研究与决策参考，不构成投资建议。")

events = db.get_events(limit=50)
if not events:
    st.info("还没有数据。请先运行：`python -m securities.pipeline`")
    st.stop()

# 已生成深度解析的事件 id 集合
analyzed_ids = {e.id for e in events if db.get_analysis_for_event(e.id) is not None}

if "expanded_id" not in st.session_state:
    st.session_state.expanded_id = None

# ---------- 单列手风琴：点卡片头展开详情，再点收起 ----------
for e in events:
    expanded = e.id == st.session_state.expanded_id
    meta = f"{e.source} · {e.publish_time} · 权重 {e.score:.1f}"
    if e.id in analyzed_ids:
        meta += " · :blue[已解析]"
    st.button(
        e.title,
        key=f"ev_{e.id}",
        type="primary" if expanded else "secondary",
        use_container_width=True,
        on_click=toggle_event,
        args=(e.id,),
    )
    st.caption(meta)
    if expanded:
        render_detail(e, st.container(border=True))
