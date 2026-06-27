"""右侧「实时财经资讯」滚动栏的纯逻辑：排序截取 + 自包含 HTML 生成。

不依赖 streamlit，便于单测。数据来源复用 securities.crawler（不另起数据层）；
本模块只负责把抓到的 NewsEvent 排好序、转成一段自包含的 HTML+CSS+JS 串，
供 app 用 st.components.v1.html 注入（iframe 沙箱，故数据须在 Python 侧备好）。
"""
import html
from datetime import datetime
from typing import Any, Dict, List, Optional

from securities.models import NewsEvent

# 各来源角标配色（克制、彼此可区分）。未知来源用中性灰。
_SOURCE_COLORS = {
    "东方财富": "#C8472B",
    "同花顺": "#1A73E8",
    "新浪财经": "#D6A100",
    "财联社": "#5F6368",
}


def _parse_dt(s: Any) -> Optional[datetime]:
    """把发布时间字符串解析为 datetime；多格式容错，失败返回 None。"""
    raw = str(s or "").strip().replace("/", "-")
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw)
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(raw[:19], fmt)
        except ValueError:
            continue
    return None


def latest_news(events: List[NewsEvent], n: int = 20) -> List[Dict[str, str]]:
    """按发布时间倒序取最新 n 条，转成给 HTML 用的轻量 dict。

    时间解析不出来的条目排到最后（datetime.min）。合并来源（"财联社/东方财富"）取首个做角标。
    """
    ordered = sorted(events, key=lambda e: _parse_dt(e.publish_time) or datetime.min,
                     reverse=True)
    return [{
        "title": e.title or "",
        "source": (e.source or "").split("/")[0],
        "url": e.url or "",
        "time": str(e.publish_time or "")[:16],
    } for e in ordered[:n]]


def build_news_html(items: List[Dict[str, str]], height: int = 420) -> str:
    """把新闻列表拼成自包含的滚动 HTML（含逐字波浪 hover）。空列表给占位提示。

    滚动：内容复制两份 + translateY(-50%) 线性循环，hover 暂停便于阅读/点击。
    标题为跳原文的 <a target=_blank>，与 Streamlit 交互无冲突。
    """
    if not items:
        return ('<div style="padding:16px;color:#9AA0A6;font-size:13px;'
                'font-family:system-ui,sans-serif;">暂无法获取实时新闻</div>')

    rows = []
    for it in items + items:   # 两份拷贝实现无缝循环
        color = _SOURCE_COLORS.get(it.get("source", ""), "#5F6368")
        rows.append(
            '<div class="ni">'
            f'<span class="src" style="background:{color}">{html.escape(it.get("source", ""))}</span>'
            f'<span class="tm">{html.escape(it.get("time", ""))}</span>'
            f'<a class="tt" href="{html.escape(it.get("url", ""), quote=True)}" '
            f'target="_blank" rel="noopener">{html.escape(it.get("title", ""))}</a>'
            '</div>')
    body = "\n".join(rows)
    # 滚动时长随条数增长，保持速度稳定（每条约 3.1s，比初版慢约 30%——用户反馈滚太快）
    duration = max(17, int(len(items) * 3.1))

    return f"""<style>
.lnw {{ height:{height}px; overflow:hidden; position:relative;
  font-family:system-ui,-apple-system,"Segoe UI",sans-serif;
  border:1px solid #DADCE0; border-radius:8px; background:#FFFFFF;
  -webkit-mask-image:linear-gradient(180deg,transparent,#000 18px,#000 calc(100% - 18px),transparent);
          mask-image:linear-gradient(180deg,transparent,#000 18px,#000 calc(100% - 18px),transparent); }}
.lnw .ticker {{ animation:lnw-scroll {duration}s linear infinite; }}
.lnw:hover .ticker {{ animation-play-state:paused; }}
@keyframes lnw-scroll {{ from {{ transform:translateY(0); }} to {{ transform:translateY(-50%); }} }}
.lnw .ni {{ padding:9px 12px; border-bottom:1px solid #EEF0F2; display:flex;
  align-items:center; gap:8px; flex-wrap:wrap; }}
.lnw .src {{ color:#fff; font-size:11px; padding:1px 7px; border-radius:10px; flex:none; }}
.lnw .tm {{ color:#9AA0A6; font-size:11px; flex:none; }}
.lnw .tt {{ display:block; width:100%; margin-top:3px; color:#202124;
  font-size:13px; line-height:1.6; text-decoration:none; transition:color .2s ease; }}
.lnw .tt:hover {{ color:#1A73E8; }}
</style>
<div class="lnw"><div class="ticker">
{body}
</div></div>"""
