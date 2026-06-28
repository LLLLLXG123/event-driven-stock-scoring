"""配色 token 与全局样式生成。单一真相来源：改配色只改这里的 COLORS。

CSS 用 string.Template 的 $name 占位（CSS 本身不含 $，无需转义大括号），
build_theme_css() 注入后返回完整 <style> 串供 app.py st.markdown。
"""
from string import Template

from securities.fonts import INTER_FONT_FACE_CSS

# 颜色 token：语义命名，方便整体调色。值改这里即全站生效。
COLORS = {
    "accent": "#1A73E8",          # 主色 / 偏利好 / 链接
    "danger": "#D93025",          # 偏利空
    "muted": "#5F6368",           # 中性 / 次要文字
    "border": "#DADCE0",          # 卡片与控件描边
    "text": "#202124",            # 主文字
    "page_bg": "#FBFCFD",         # 整页背景
    "grid": "#EEF0F2",            # 背景网格线
    "card_bg": "#FFFFFF",         # 卡片白底
    "primary_bg": "#F0F4FA",      # 展开卡片浅蓝底
    "primary_border": "#D2E3FC",  # 展开卡片浅蓝描边
    "hint": "#9AA0A6",            # 最浅的说明文字
    "hover_bg": "#F1F3F4",        # 刷新按钮 hover 浅灰
    "active_bg": "#E8EAED",       # 刷新按钮 active 更深灰
}

_CSS_TEMPLATE = Template("""
<style>
/* 整页背景：极淡的平铺细网格线（参考 Tiles 观感）。
   双向 linear-gradient 画 1px 浅灰线，40px 一格；够淡，不抢榜单注意力。 */
[data-testid="stAppViewContainer"] {
    background-color: $page_bg;
    background-image:
        linear-gradient(to right, $grid 1px, transparent 1px),
        linear-gradient(to bottom, $grid 1px, transparent 1px);
    background-size: 40px 40px;
    font-family: "Inter", "PingFang SC", "Microsoft YaHei",
                 "HarmonyOS Sans SC", "Noto Sans CJK SC",
                 -apple-system, system-ui, sans-serif;
    font-feature-settings: "tnum";
}
/* 顶栏透明，让网格背景透上去 */
[data-testid="stHeader"] { background: transparent; }
/* 关闭浏览器滚动锚定：切换事件时由脚本显式控制滚动，不要浏览器在上一条详情塌陷时
   自动补偿位置（否则会出现「先往上一截再定位」的两段式位移）。 */
html, body, [data-testid="stAppViewContainer"], [data-testid="stMain"] {
    overflow-anchor: none;
}
/* B9 实时资讯吸顶（只钉资讯、概览正常滚动）：资讯在右栏底部，滚到顶端时 sticky 钉住。
   sticky 需「下方有可粘行程」才能持续钉住——故让含资讯的右栏撑满整行高度（与中栏等高），
   并把其纵向块 height:100%，使资讯下方留出空高度作为行程；否则资讯是末元素、下方无空间，
   一碰顶即松开（=不固定）。`:has(> .st-key-...)` 精确命中「直接包含资讯的那个纵向块」。 */
[data-testid="stColumn"]:has(.st-key-live_news_panel) { align-self: stretch; }
/* 从列到「直接含资讯面板的纵向块」整条链补 height:100%（各层默认 height:auto，auto 的
   100% 仍是 auto、传不下去）。按真实 DOM（用户提供 JS 路径）精确命中资讯面板的三层祖先：
   列直接子包裹(A) → stLayoutWrapper(B) → 含面板的 stVerticalBlock(C)。用 :has 只命中
   「祖先链」，不波及面板内部子块。链撑满后资讯（末元素）下方留出空高度=可粘行程，sticky 才持续钉住。 */
[data-testid="stColumn"]:has(.st-key-live_news_panel) > div:has(.st-key-live_news_panel),
[data-testid="stColumn"]:has(.st-key-live_news_panel) [data-testid="stLayoutWrapper"]:has(> [data-testid="stVerticalBlock"] > .st-key-live_news_panel),
[data-testid="stColumn"]:has(.st-key-live_news_panel) [data-testid="stVerticalBlock"]:has(> .st-key-live_news_panel) {
    height: 100%;
}
.st-key-live_news_panel { position: sticky; top: 16px; z-index: 5; }
/* 滚动锚定：切换事件后把被点项（按钮 key 类 .st-key-ev_*）滚到视口顶部时，
   顶部只留 12px 间距——让被点新闻的标题+已解析贴顶、上一条不再露出（用户拍板落点）。
   命中 Streamlit 为带 key 组件自动生成的类，不注入锚点 */
[class*="st-key-ev_"] { scroll-margin-top: 12px; }
/* 三栏布局：整页限宽居中，中栏阅读宽度与旧版 920px 阅读栏相近 */
div[data-testid="stMainBlockContainer"], .main .block-container {
    max-width: 1500px;
    margin: 0 auto;
}
/* 事件卡片头：未展开 = 白底细灰框；展开(primary) = 浅蓝底 + 左侧4px蓝线 */
div.stButton { margin-top: 14px; }
div.stButton > button {
    text-align: left;
    justify-content: flex-start;
    border-radius: 8px;
    font-weight: 500;
    color: $text;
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
    background: $card_bg;
    border: 1px solid $border;
}
div.stButton > button[kind="secondary"]:hover {
    border-color: $accent;
    color: $accent;
}
div.stButton > button[kind="primary"] {
    background: $primary_bg;
    border: 1px solid $primary_border;
    border-left: 4px solid $accent;
    color: $accent;
}
div.stButton > button[kind="primary"]:hover,
div.stButton > button[kind="primary"]:active,
div.stButton > button[kind="primary"]:focus:not(:active) {
    background: $primary_bg;
    border: 1px solid $primary_border;
    border-left: 4px solid $accent;
    color: $accent;
}
/* 三个紧凑指标卡片 */
.metric-row { display: flex; gap: 12px; margin: 4px 0 16px 0; }
.metric-card {
    flex: 1;
    background: $card_bg;
    border: 1px solid $border;
    border-radius: 8px;
    padding: 14px 16px;
}
.metric-card .label { font-size: 0.8rem; color: $muted; }
.metric-card .value { font-size: 1.6rem; font-weight: 700; margin: 2px 0; color: $text; }
.metric-card .value.pos { color: $accent; }
.metric-card .value.neg { color: $danger; }
.metric-card .value.neu { color: $muted; }
.metric-card .tag  { font-size: 0.78rem; color: $muted; }
.metric-card .hint { font-size: 0.72rem; color: $hint; margin-top: 6px; }

/* 「刷新数据」按钮：仿 shadcn outline 变体——白底+细灰描边+圆角+淡投影，
   hover 变浅灰底（而非全局 secondary 的蓝字）。用 key 类 .st-key-refresh_btn
   精准命中这一个按钮，不影响事件卡片。需 Streamlit ≥ 1.39（key 类支持）。
   选择器带足特异性，压过上面 button[kind="secondary"] 的规则。 */
.st-key-refresh_btn div.stButton > button[kind="secondary"] {
    background: $card_bg;
    border: 1px solid $border;
    border-radius: 8px;
    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.05);
    color: $text;
    font-weight: 500;
    transition: background-color 0.15s ease, border-color 0.15s ease;
}
.st-key-refresh_btn div.stButton > button[kind="secondary"]:hover,
.st-key-refresh_btn div.stButton > button[kind="secondary"]:focus:not(:active) {
    background: $hover_bg;
    border-color: $border;
    color: $text;
}
.st-key-refresh_btn div.stButton > button[kind="secondary"]:active {
    background: $active_bg;
    border-color: $border;
    color: $text;
}
</style>
""")


def build_theme_css(colors: dict = None) -> str:
    """把颜色 token 注入 CSS 模板，并在 <style> 内嵌入 Inter @font-face。"""
    css = _CSS_TEMPLATE.substitute(colors or COLORS)
    return css.replace("<style>", "<style>\n" + INTER_FONT_FACE_CSS, 1)
