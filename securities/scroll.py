"""切换事件后把被点项平滑滚到视口顶部的脚本（纯函数产 HTML，供 app.py 用 st.iframe 注入）。

Streamlit 无「滚动到某元素」的官方 API。借 st.iframe 的 srcdoc（同源）iframe：
脚本从 iframe 用 window.parent 够到父页面的目标元素并 scrollIntoView。
本地单机同源、浏览器放行；非官方契约，跨版本以实跑为准。

用 querySelector 命中 Streamlit 为带 key 组件**自动生成**的 `.st-key-<key>` 类，
而非注入空 <span> 锚点——后者是往 React 虚拟 DOM 塞原始 HTML，rerun 重排时
会触发 React `removeChild` 报错（B8 实跑暴露）。
"""


def build_scroll_into_view_html(selector: str) -> str:
    """生成滚动脚本 HTML。selector 为父页面 CSS 选择器（如 '.st-key-ev_42'，内部生成、无注入面）。"""
    return (
        "<!doctype html><html><head><meta charset='utf-8'></head><body>"
        "<script>"
        f"const el = window.parent.document.querySelector('{selector}');"
        "if (el) { el.scrollIntoView({behavior: 'smooth', block: 'start'}); }"
        "</script>"
        "</body></html>"
    )
