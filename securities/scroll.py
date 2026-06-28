"""切换事件后把被点项滚到视口顶部的脚本（纯函数产 HTML，供 app.py 用 st.iframe 注入）。

Streamlit 无「滚动到某元素」的官方 API。借 st.iframe 的 srcdoc（同源）iframe：
脚本从 iframe 用 window.parent 够到父页面的目标元素并 scrollIntoView。
本地单机同源、浏览器放行；非官方契约，跨版本以实跑为准。

要点（均由 B8 实跑暴露后定型）：
- 用 querySelector 命中 Streamlit 为带 key 组件**自动生成**的 `.st-key-<key>` 类，
  而非注入空 <span> 锚点——后者往 React 虚拟 DOM 塞原始 HTML，rerun 重排触发 removeChild。
- app 把承载本脚本的 iframe **常驻列表末尾、永不增删**（无目标时吃 NOOP_HTML），
  避免「中途增删元素」再次触发 React removeChild、也避免「新挂载 iframe 被自动滚入视口」乱拽。
- **平滑** smooth 滚动 + 单帧 requestAnimationFrame：等父页面 rerun 布局 settle 后再滚。
  两段式位移已由 theme 的 overflow-anchor:none（关滚动锚定）+ 常驻 iframe（无自动滚组件）根除，
  故 smooth 是干净的单段滑动。
"""

# 常驻末尾 iframe 在「无滚动目标」时吃这份空文档：不含脚本、不滚动。
NOOP_HTML = "<!doctype html><html></html>"


def build_scroll_into_view_html(selector: str) -> str:
    """生成滚动脚本 HTML。selector 为父页面 CSS 选择器（如 '.st-key-ev_42'，内部生成、无注入面）。"""
    return (
        "<!doctype html><html><head><meta charset='utf-8'></head><body>"
        "<script>"
        "const raf = window.parent.requestAnimationFrame || window.requestAnimationFrame;"
        "raf(function () {"
        f"  const el = window.parent.document.querySelector('{selector}');"
        "  if (el) { el.scrollIntoView({behavior: 'smooth', block: 'start'}); }"
        "});"
        "</script>"
        "</body></html>"
    )
