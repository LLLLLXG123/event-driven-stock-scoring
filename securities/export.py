"""把事件榜单+AI解析导出成 CSV / Markdown 的纯函数。不依赖 streamlit，可单测。"""
import csv
import io
from datetime import datetime
from typing import Dict, List

from securities.models import Analysis, NewsEvent
from securities.views import direction_info

CSV_HEADER = ["标题", "来源", "发布时间", "权重", "事件类型", "产业链",
              "受益标的", "受损标的", "短期情绪", "长期趋势", "置信度",
              "短期理由", "长期理由", "原文链接"]


def _fmt_targets(items) -> str:
    """[{name,code,reason}] -> "名称(代码): 理由；…"；空列表 -> 空串。"""
    parts = []
    for it in items or []:
        name, code, reason = it.get("name", ""), it.get("code", ""), it.get("reason", "")
        head = f"{name}({code})" if code else name
        parts.append(f"{head}: {reason}" if reason else head)
    return "；".join(parts)


def events_to_csv(events: List[NewsEvent],
                  analyses_map: Dict[int, Analysis]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(CSV_HEADER)
    for e in events:
        a = analyses_map.get(e.id)
        base = [e.title, e.source or "", e.publish_time or "", f"{e.score:.1f}"]
        if a is None:
            w.writerow(base + ["", "", "", "", "", "", "", "", "", e.url or ""])
        else:
            w.writerow(base + [
                a.event_type or "", a.industry_chain or "",
                _fmt_targets(a.beneficiaries), _fmt_targets(a.losers),
                f"{a.short_term_score:+.1f}", f"{a.long_term_score:+.1f}",
                f"{a.confidence:.0%}",
                a.short_term_reason or "", a.long_term_reason or "",
                e.url or "",
            ])
    return buf.getvalue()
