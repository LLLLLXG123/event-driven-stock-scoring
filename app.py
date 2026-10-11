from datetime import date, datetime

import streamlit as st
import yaml

from securities.storage import Storage
from securities.theme import build_theme_css
from securities.export import events_to_csv, events_to_markdown
from securities.live_news import build_news_html, latest_news
from securities.scoring import apply_timeliness, half_life_map, load_knowledge_base
from securities.scroll import NOOP_HTML, build_scroll_into_view_html
from securities.views import (DEFAULT_TIERS, TIER_ORDER, base_score, direction_info, filter_events,
                              materiality_tier, novelty_label, overview_stats, paginate_events,
                              tier_counts)

st.set_page_config(page_title="事件驱动选股", layout="wide")

# 中栏一次渲染的事件数上限：Streamlit 每次点击都整页 rerun 重建全部按钮，
# 列表过长（库内上千条）会卡到「点不开」（见 docs/2026-06-27 体检 A4）。
# 默认只渲染前 N 条，底部「加载更多」每次 +STEP。
DEFAULT_VISIBLE = 30
LOAD_MORE_STEP = 30


@st.cache_resource
def get_storage():
    """Storage 实例每进程只建一次、init_db 只跑一次（不再每次 rerun 重跑
    ALTER 检查）。配合 storage 的 WAL + busy_timeout 缓解多人 locked。"""
    db = Storage("securities.db")
    db.init_db()
    return db


def _direction_strong() -> float:
    """方向标注阈值，业务可调，读 config/scoring.yaml 的 thresholds（单一真相来源）。"""
    try:
        with open("config/scoring.yaml", encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
        return float((cfg.get("thresholds") or {}).get("direction_strong", 2))
    except (OSError, ValueError, TypeError):
        return 2.0


def _default_half_life() -> float:
    """时效兜底半衰期（未命中事件类型时用），业务可调，读 config/scoring.yaml。"""
    try:
        with open("config/scoring.yaml", encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
        return float((cfg.get("thresholds") or {}).get("default_half_life_days", 14))
    except (OSError, ValueError, TypeError):
        return 14.0


def _tier_thresholds() -> dict:
    """显著性档位阈值，读 config/scoring.yaml 的 tiers（修订稿 §15.4 第 1 项）。"""
    try:
        with open("config/scoring.yaml", encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
        t = cfg.get("tiers") or {}
        return {"major": float(t.get("major", DEFAULT_TIERS["major"])),
                "notable": float(t.get("notable", DEFAULT_TIERS["notable"]))}
    except (OSError, ValueError, TypeError):
        return dict(DEFAULT_TIERS)


TIERS = _tier_thresholds()
# 档位在列表中的写法：重大用主色加粗，其余纯文本（克制，不加色块/emoji）
TIER_MARKUP = {"重大": ":blue[**重大**]", "值得关注": "值得关注", "一般": "一般"}


@st.cache_resource
def get_novelty_weight():
    """新颖度用的冻结 IDF（validation/novelty_idf.json，§17），每进程读一次。缺文件返回 None。"""
    import json
    try:
        with open("validation/novelty_idf.json", encoding="utf-8") as f:
            frozen = json.load(f)
    except OSError:
        return None
    idf, unseen = frozen["idf"], frozen["unseen"]
    return lambda b: idf.get(b, unseen)


def novelty_caption(event) -> str:
    """详情"新颖度"一行：首发 / 跟进报道（附最相似前文）。按事件缓存在会话里，入库流程不受影响。"""
    cache = st.session_state.setdefault("novelty_cache", {})
    if event.id in cache:
        return cache[event.id]
    w = get_novelty_weight()
    if w is None:
        return ""
    from securities.novelty import nearest_prior
    nov, near = nearest_prior(event.title, event.content, event.publish_time,
                              ((e.title, e.content, e.publish_time, e) for e in events
                               if e.id != event.id), w)
    label = novelty_label(nov)
    if label is None:
        text = ""
    elif label == "首发" or near is None:
        text = f"新颖度：首发（{nov:.2f}，此前 5 天无高度相似报道）"
    else:
        text = (f"新颖度：跟进报道（{nov:.2f}）· 相似前文 {str(near.publish_time)[5:16]}"
                f"《{near.title[:40]}》")
    cache[event.id] = text
    return text


@st.cache_resource
def get_half_life_map():
    """从知识库提取 {事件类型: 半衰期天数}，每进程读一次。"""
    try:
        return half_life_map(load_knowledge_base("config/knowledge_base.yaml"))
    except Exception:
        return {}


db = get_storage()
DIRECTION_STRONG = _direction_strong()
DEFAULT_HALF_LIFE = _default_half_life()
HALF_LIFE_MAP = get_half_life_map()

# ---------- 全局样式：配色 token 与 CSS 集中在 securities/theme.py ----------
st.markdown(build_theme_css(), unsafe_allow_html=True)


# ---------- 小工具 ----------
def metric_cards_html(analysis) -> str:
    """三个紧凑指标卡片：大号数字着色 + 方向标注 + 浅灰说明。"""
    s_label, s_cls = direction_info(analysis.short_term_score, DIRECTION_STRONG)
    l_label, l_cls = direction_info(analysis.long_term_score, DIRECTION_STRONG)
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
    """严格单开：再点当前条收起，点其他条切换；切到新条时记滚动目标。"""
    if st.session_state.expanded_id == event_id:
        st.session_state.expanded_id = None
    else:
        st.session_state.expanded_id = event_id
        st.session_state.scroll_target = event_id


def load_more():
    """「加载更多」：多渲染一批事件（每次 +LOAD_MORE_STEP）。"""
    st.session_state.visible_count += LOAD_MORE_STEP


@st.fragment
def render_event_list(filtered, analyzed_ids):
    """中栏单列手风琴（fragment：点选只重渲染本块，左/右栏不重算、不闪）。

    切换末尾按需注入滚动脚本，把被点项平滑滚到视口顶部（每次只滚一次）。
    """
    if not filtered:
        st.info("无匹配事件，试试放宽筛选条件。")
    visible, remaining = paginate_events(filtered, st.session_state.visible_count)
    for e in visible:
        expanded = e.id == st.session_state.expanded_id
        meta = f"{TIER_MARKUP[materiality_tier(base_score(e), TIERS)]} · {e.source} · {e.publish_time}"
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
    if remaining > 0:
        st.button(f"加载更多（还有 {remaining} 条）", key="load_more_btn",
                  use_container_width=True, on_click=load_more)
    # 滚动锚定触发器：**常驻列表末尾、永不增删**（稳定元素 → 不触发 React removeChild、
    # 也无「新挂载 iframe 被自动滚入视口」乱拽）。有目标时注入滚到该按钮的脚本，
    # 否则吃 NOOP_HTML（不滚）。命中按钮自身 key 类 .st-key-ev_<id>。
    target = st.session_state.get("scroll_target")
    scroll_html = (build_scroll_into_view_html(f".st-key-ev_{target}")
                   if target is not None else NOOP_HTML)
    st.iframe(scroll_html, height=1)
    if target is not None:
        st.session_state.scroll_target = None


@st.cache_resource
def get_llm():
    """LLM 客户端每进程建一次、复用，避免每次按需解析都重建 + 重读 .env。"""
    from dotenv import load_dotenv
    from securities.llm_client import LLMClient
    load_dotenv()
    return LLMClient()


def analyze_on_demand(event):
    """按需解析：库里没有该事件解析时，实时调一次 API 并存库。失败返回 None（已弹错误）。"""
    from securities.analysis import analyze_event
    try:
        with st.spinner("正在生成 AI 解析（约几秒）…"):
            analysis = analyze_event(event, get_llm(), evidence=event.score_detail)
        db.save_analysis(analysis)
        # 新解析入库 → 整页 rerun 同步右栏「已解析 N 条」/概览/导出（慢路径，仅首次解析触发；
        # 已缓存项之间的切换不走这里，是纯 fragment 局部 rerun）。
        st.rerun(scope="app")
        return analysis
    except Exception as exc:
        st.error(f"解析失败：{exc}\n\n请检查 .env 的 DEEPSEEK_API_KEY、网络后重试。")
        return None


def render_detail(event, container):
    """在卡片下方的容器里渲染事件详情。"""
    with container:
        base = base_score(event)
        top = (f"显著性 {materiality_tier(base, TIERS)}（重要性 {base:.1f}）· "
               f"{event.source} · {event.publish_time}")
        if event.url:
            top += f" · [查看原文 ↗]({event.url})"
        st.markdown(top)
        if event.score_detail:
            dims = {k: v for k, v in event.score_detail.items()
                    if not k.startswith("_")}
            if dims:
                basis = "；".join(
                    f"{v['label']}·{v['tier']}（{v['word']}）"
                    for v in dims.values())
                st.caption(f"评分依据：{basis}")
            t = event.score_detail.get("_timeliness")
            if t:
                age = t.get("age_days")
                age_txt = f"{age} 天前" if age is not None else "发布时间未知"
                st.caption(
                    f"时效：重要性 {t['base']:.1f} × 新鲜度 {t['freshness']:.2f}"
                    f"（{age_txt}，半衰期 {int(t['half_life_days'])} 天）"
                    f"= 排序分 {event.score:.1f}")
        nov_text = novelty_caption(event)
        if nov_text:
            st.caption(nov_text)
        with st.expander("新闻原文", expanded=False):
            st.write(event.content)

        analysis = db.get_analysis_for_event(event.id)
        if analysis is None:
            analysis = analyze_on_demand(event)
            if analysis is None:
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


@st.cache_data(ttl=60, show_spinner=False)
def get_live_news(n: int = 20):
    """实时资讯流：复用 crawler 抓多源、取最新 n 条。纯展示，不入库不打分。失败返回空。

    @st.cache_data(ttl=60) 缓存 60 秒，避免每次 rerun 都打三个站、降低被限频风险。
    """
    from securities.crawler import fetch_all
    from securities.pipeline import _enabled_sources, load_config_kb
    try:
        config, _ = load_config_kb()
        events = fetch_all(enabled=_enabled_sources(config))
    except Exception:
        return []
    return latest_news(events, n)


@st.fragment(run_every=60)
def render_live_news():
    """右侧「实时财经资讯」滚动栏，每 60 秒局部自动刷新（fragment，不整页 rerun）。"""
    st.markdown("**实时财经资讯**")
    st.caption("来源：东财 / 同花顺 / 新浪")
    # st.iframe（1.56+ 推荐）替代已弃用的 st.components.v1.html，可直接吃 HTML 字符串
    st.iframe(build_news_html(get_live_news()), height=460)


# ---------- 顶部栏：左上角说明气泡 + 标题 ----------
with st.popover("说明"):
    st.markdown(
        "- **显著性档位**：重大（约前 1%）/ 值得关注（约前 10%）/ 一般。由主体层级、动作强度、"
        "事件类型、影响范围四个维度的知识库规则打分后分档（词库见 `config/knowledge_base.yaml`）；"
        "展开详情可见重要性原分与命中依据。\n"
        "- **新颖度**：与此前 5 天新闻的文本重合程度，分「首发」与「跟进报道」，"
        "帮助识别重复消息；仅供阅读参考，不影响档位。\n"
        "- **怎么理解档位**：已知群组检验通过；市场检验显示中低分段的分差与股价反应无关，"
        "只有最顶端事件伴随更大反应的迹象（待新数据复制）。所以请把档位当作"
        "「值不值得先看」的筛选，而不是对涨跌幅度的预测。\n"
        "- **短期情绪**：对未来约 1–5 个交易日情绪面的影响，-5（利空）~ +5（利好）。\n"
        "- **长期趋势**：对基本面/趋势的影响，-5 ~ +5。\n"
        "- **置信度**：模型对本次判断的把握，0%~100%。\n"
        "- **点开任意一条**新闻即按需生成 AI 深度解析；已解析的会缓存，再点秒开。"
    )
    st.caption("更新数据：点右上角「刷新数据」抓取最新新闻入库；"
               "也可命令行 `python -m securities.pipeline`（含预解析）。")

col_title, col_refresh = st.columns([4, 1])
with col_title:
    st.title("事件驱动股票影响分析")
    st.caption("仅供研究与决策参考，不构成投资建议。")
with col_refresh:
    refresh = st.button("刷新数据", key="refresh_btn", use_container_width=True,
                        help="抓取多源新闻、去重入库并对榜首做 AI 解析")
    st.caption("会消耗少量 DeepSeek token")

if refresh:
    from dotenv import load_dotenv

    from securities.pipeline import fetch_and_ingest, load_config_kb

    load_dotenv()
    try:
        config, kb = load_config_kb()
        with st.spinner("正在抓取新闻并入库…"):
            n = fetch_and_ingest(db, config, kb)
        st.success(f"完成：抓取 {n} 条，已去重入库并更新榜单。"
                   "点开感兴趣的新闻即可生成 AI 解析。")
        st.rerun()
    except Exception as exc:  # 网络/接口问题都不该把页面打挂
        st.error(
            f"刷新失败：{exc}\n\n"
            "请检查网络是否正常，或稍后重试（akshare 接口可能临时不可用）。"
        )

# A2：拉全量（去掉旧 2000 硬上限，避免逼近上限静默丢事件）；UI 性能由渲染层分页（A4）保证
events = db.get_events()
if not events:
    st.info("还没有数据。点上方“刷新数据”，或在命令行运行：`python -m securities.pipeline`")
    st.stop()
# 按当天动态算「重要性 × 时效」综合分并重排：影响持久的旧闻仍靠前，不重要的随时间下沉
events = apply_timeliness(events, date.today(), HALF_LIFE_MAP, DEFAULT_HALF_LIFE)

analyzed_ids = db.get_analyzed_ids()

if "expanded_id" not in st.session_state:
    st.session_state.expanded_id = None
if "visible_count" not in st.session_state:
    st.session_state.visible_count = DEFAULT_VISIBLE
if "scroll_target" not in st.session_state:
    st.session_state.scroll_target = None

col_filter, col_list, col_stats = st.columns([1.1, 2.6, 1.2], gap="large")

# ---------- 左栏：筛选 ----------
with col_filter:
    st.markdown("**筛选**")
    keyword = st.text_input("关键词", placeholder="标题或正文包含…")
    picked_tiers = st.multiselect("显著性档位", TIER_ORDER, default=TIER_ORDER)
    tiers = set(picked_tiers) if picked_tiers and len(picked_tiers) < len(TIER_ORDER) else None
    only_analyzed = st.checkbox("仅看已解析")
    all_sources = sorted({s for e in events
                          for s in str(e.source or "").split("/") if s})
    picked_sources = st.multiselect("来源", all_sources, default=all_sources)
    # 全选或全不选都视为不过滤（全不选清空页面只会造成困惑）
    sources = (set(picked_sources)
               if picked_sources and len(picked_sources) < len(all_sources) else None)
    picked = st.date_input("日期范围（按发布时间）", value=(), format="YYYY-MM-DD")
    # 只选了一个端点的中间态视为不过滤，避免半区间误杀
    date_range = tuple(picked) if isinstance(picked, tuple) and len(picked) == 2 else None

filtered = filter_events(events, analyzed_ids, keyword=keyword,
                         only_analyzed=only_analyzed, tiers=tiers, tier_thresholds=TIERS,
                         sources=sources, date_range=date_range)

# ---------- 中栏：单列手风琴（fragment 局部 rerun + 滚动锚定，见 B8） ----------
with col_list:
    render_event_list(filtered, analyzed_ids)

# ---------- 右栏：概览（口径跟随筛选结果） ----------
with col_stats:
    # 一次批量查询拿到所有解析，替代逐事件 N+1（保持 filtered 顺序）
    analyses_map = db.get_analyses_for_events(
        [e.id for e in filtered if e.id in analyzed_ids])
    analyses = [analyses_map[e.id] for e in filtered if e.id in analyses_map]
    if filtered:
        ts = datetime.now().strftime("%Y%m%d_%H%M")
        st.download_button(
            "导出 CSV", data=events_to_csv(filtered, analyses_map, TIERS).encode("utf-8-sig"),
            file_name=f"事件导出_{ts}.csv", mime="text/csv",
            use_container_width=True)
        st.download_button(
            "导出 Markdown",
            data=events_to_markdown(filtered, analyses_map, DIRECTION_STRONG, TIERS).encode("utf-8"),
            file_name=f"事件导出_{ts}.md", mime="text/markdown",
            use_container_width=True)
    stats = overview_stats(filtered, analyzed_ids, analyses, date.today())
    st.markdown("**概览**")
    st.caption(f"事件 {stats['total']} 条 · 已解析 {stats['analyzed']} 条 · "
               f"今日新增 {stats['today_new']} 条")
    if stats["total"]:
        st.markdown("显著性档位")
        for name, cnt in tier_counts(filtered, TIERS).items():
            st.caption(f"{name} × {cnt}")
    if stats["hot_chains"]:
        st.markdown("热点产业链")
        for name, cnt in stats["hot_chains"]:
            st.caption(f"{name} × {cnt}")
        st.caption("样本仅含 Top N 解析，参考为主。")
    if stats["last_fetched"]:
        st.caption(f"最近更新：{stats['last_fetched'][:16].replace('T', ' ')}")

    st.divider()
    render_live_news()
