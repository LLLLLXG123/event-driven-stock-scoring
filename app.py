import streamlit as st

from securities.storage import Storage

st.set_page_config(page_title="事件驱动选股", layout="wide")
db = Storage("securities.db")
db.init_db()

# ---------- 全局样式：统一色板，集中管理 ----------
THEME_CSS = """
<style>
/* 事件卡片头：未展开 = 白底细灰框；展开(primary) = 浅蓝底 + 左侧4px蓝线 */
div.stButton > button {
    text-align: left;
    justify-content: flex-start;
    border-radius: 8px;
    font-weight: 500;
    color: #202124;
}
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
def direction_tag(score: float) -> str:
    """把 -5~+5 的分数翻译成带颜色的利好/利空标签。"""
    if score >= 2:
        return "🟢 **偏利好**"
    if score <= -2:
        return "🔴 **偏利空**"
    return "⚪ **中性/影响有限**"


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


def select_event(event_id):
    st.session_state.selected_id = event_id


def render_detail(event, container):
    """在右侧栏渲染单个事件的详情。"""
    with container:
        st.header(event.title)
        st.caption(f"{event.source} · {event.publish_time} · 权重 {event.score:.1f}")
        if event.url:
            st.markdown(f"[查看原文 ↗]({event.url})")
        with st.expander("展开新闻原文", expanded=False):
            st.write(event.content)
        st.divider()

        analysis = db.get_analysis_for_event(event.id)
        if analysis is None:
            st.info("该事件不在 Top N，暂未生成深度解析。"
                    "可在 `config/scoring.yaml` 调大 `top_n` 后重跑流水线。")
            return

        st.subheader("📊 影响评分")
        c1, c2, c3 = st.columns(3)
        c1.metric("短期情绪", f"{analysis.short_term_score:+.1f}",
                  help="对未来约 1–5 个交易日情绪面的影响，范围 -5（利空）~ +5（利好）。")
        c2.metric("长期趋势", f"{analysis.long_term_score:+.1f}",
                  help="对行业/公司基本面与中长期趋势的影响，范围 -5 ~ +5。")
        c3.metric("置信度", f"{analysis.confidence:.0%}",
                  help="模型对本次判断的把握程度，越高代表逻辑越确定。")
        t1, t2 = st.columns(2)
        t1.markdown(f"短期：{direction_tag(analysis.short_term_score)}　"
                    f"长期：{direction_tag(analysis.long_term_score)}")
        t2.progress(min(max(analysis.confidence, 0.0), 1.0),
                    text=f"置信度 {analysis.confidence:.0%}")
        st.divider()

        d1, d2 = st.columns(2)
        with d1:
            st.subheader("事件类型")
            st.write(analysis.event_type or "—")
        with d2:
            st.subheader("受影响产业链")
            st.write(analysis.industry_chain or "—")
        st.divider()

        st.subheader("🟢 受益标的")
        if analysis.beneficiaries:
            st.table(cn_table(analysis.beneficiaries))
        else:
            st.write("—")

        st.subheader("🔴 受损标的")
        if analysis.losers:
            st.table(cn_table(analysis.losers))
        else:
            st.write("—")


# ---------- 顶部栏：左上角说明气泡 + 标题 ----------
with st.popover("说明"):
    st.markdown(
        "- **权重**：事件重要性，由关键词+来源打分（见 `config/scoring.yaml`）。\n"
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

# 默认选中第一条（权重最高）
if "selected_id" not in st.session_state:
    st.session_state.selected_id = events[0].id

# ---------- 左右分栏：左榜单 / 右详情，点击不跳页 ----------
left, right = st.columns([2, 3], gap="large")

with left:
    st.subheader("事件榜单")
    st.caption("按影响权重排序，点击查看右侧详情")
    list_box = st.container(height=620)
    with list_box:
        for e in events:
            flame = "🔥 " if e.score >= 7 else ""
            robot = " 🤖" if e.id in analyzed_ids else ""
            btn_type = "primary" if e.id == st.session_state.selected_id else "secondary"
            st.button(
                f"{flame}[{e.score:.1f}] {e.title}{robot}",
                key=f"ev_{e.id}",
                type=btn_type,
                use_container_width=True,
                on_click=select_event,
                args=(e.id,),
            )
            st.caption(f"{e.source} · {e.publish_time}")

# 找当前选中的事件（若数据刷新后 id 失效，回退到第一条）
current = next((e for e in events if e.id == st.session_state.selected_id), events[0])
render_detail(current, right)
