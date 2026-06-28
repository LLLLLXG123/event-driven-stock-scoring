"""切换事件后把被点项平滑滚到视口顶部的脚本（纯函数产 HTML，供 app.py 用 st.iframe 注入）。

Streamlit 无「滚动到某元素」的官方 API。借 st.iframe 的 srcdoc（同源）iframe：
脚本从 iframe 用 window.parent 够到父页面的锚点元素并 scrollIntoView。
本地单机同源、浏览器放行；非官方契约，跨版本以实跑为准。
"""


def build_scroll_into_view_html(anchor_id: str) -> str:
    """生成滚动脚本 HTML。anchor_id 形如 'ev-anchor-{event_id}'（内部生成、无注入面）。"""
    return (
        "<!doctype html><html><head><meta charset='utf-8'></head><body>"
        "<script>"
        f"const el = window.parent.document.getElementById('{anchor_id}');"
        "if (el) { el.scrollIntoView({behavior: 'smooth', block: 'start'}); }"
        "</script>"
        "</body></html>"
    )
