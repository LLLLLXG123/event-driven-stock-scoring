"""切换事件后把被点项平滑滚到视口顶部的脚本（纯函数产 HTML，供 app.py 用 st.iframe 注入）。

Streamlit 无「滚动到某元素」的官方 API。借 st.iframe 的 srcdoc（同源）iframe：
脚本从 iframe 用 window.parent 够到父页面的目标元素并 scrollIntoView。
本地单机同源、浏览器放行；非官方契约，跨版本以实跑为准。

用 querySelector 命中 Streamlit 为带 key 组件**自动生成**的 `.st-key-<key>` 类，
而非注入空 <span> 锚点——后者是往 React 虚拟 DOM 塞原始 HTML，rerun 重排时
会触发 React `removeChild` 报错（B8 实跑暴露）。
"""


def build_scroll_into_view_html(selector: str) -> str:
    """生成滚动脚本 HTML。selector 为父页面 CSS 选择器（如 '.st-key-ev_42'，内部生成、无注入面）。

    滚动**延后一拍**触发：点下方一条时上一条详情塌陷 + 新详情展开，布局还在变，
    且浏览器自身的滚动锚定会插一脚；若立刻滚会按按钮临时位置落到详情中部（实跑暴露：
    自上往下点开跳到受损标的行）。用 双 requestAnimationFrame + setTimeout 等父页面
    rerun 的布局/锚定 settle 后再滚，确保按按钮**最终位置**对齐、且是最后一个滚动动作。
    """
    return (
        "<!doctype html><html><head><meta charset='utf-8'></head><body>"
        "<script>"
        "function go() {"
        f"  const el = window.parent.document.querySelector('{selector}');"
        "  if (el) { el.scrollIntoView({behavior: 'smooth', block: 'start'}); }"
        "}"
        "const raf = window.parent.requestAnimationFrame || window.requestAnimationFrame;"
        "raf(function () { raf(function () { setTimeout(go, 120); }); });"
        "</script>"
        "</body></html>"
    )
