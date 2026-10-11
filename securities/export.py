"""把事件榜单+AI解析导出成 CSV / Markdown 的纯函数。不依赖 streamlit，可单测。"""
import csv
import io
from datetime import datetime
from typing import Dict, List, Optional

from securities.models import Analysis, NewsEvent
from securities.views import DEFAULT_TIERS, base_score, direction_info, materiality_tier

CSV_HEADER = ["标题", "来源", "发布时间", "权重", "显著性档位", "事件类型", "产业链",
              "受益标的", "受损标的", "短期情绪", "长期趋势", "置信度",
              "短期理由", "长期理由", "原文链接"]


def _fmt_targets(items: Optional[List[dict]]) -> str:
    """[{name,code,reason}] -> "名称(代码): 理由；…"；空列表 -> 空串。"""
    parts = []
    for it in items or []:
        name, code, reason = it.get("name", ""), it.get("code", ""), it.get("reason", "")
        head = f"{name}({code})" if code else name
        parts.append(f"{head}: {reason}" if reason else head)
    return "；".join(parts)


def _tier(e: NewsEvent, thresholds: Optional[Dict[str, float]]) -> str:
    """显著性档位按重要性原分判定（与界面口径一致）；"权重"列仍是含时效的排序分。"""
    return materiality_tier(base_score(e), thresholds or DEFAULT_TIERS)


def events_to_csv(events: List[NewsEvent],
                  analyses_map: Dict[int, Analysis],
                  tier_thresholds: Optional[Dict[str, float]] = None) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(CSV_HEADER)
    for e in events:
        a = analyses_map.get(e.id) if e.id is not None else None
        base = [e.title, e.source or "", e.publish_time or "", f"{e.score:.1f}",
                _tier(e, tier_thresholds)]
        if a is None:
            w.writerow(base + [""] * 9 + [e.url or ""])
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


def events_to_markdown(events: List[NewsEvent],
                       analyses_map: Dict[int, Analysis],
                       strong: float = 2.0,
                       tier_thresholds: Optional[Dict[str, float]] = None) -> str:
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [f"# 事件导出 · {ts} · 共 {len(events)} 条", ""]
    for i, e in enumerate(events, 1):
        lines.append(f"## {i}. {e.title}（显著性 {_tier(e, tier_thresholds)} · 权重 {e.score:.1f}）")
        meta = f"- 来源 {e.source or '—'} · {e.publish_time or '—'}"
        if e.url:
            meta += f" · [原文]({e.url})"
        lines.append(meta)
        a = analyses_map.get(e.id) if e.id is not None else None
        if a is None:
            lines.append("- （未生成深度解析）")
            lines.append("")
            continue
        lines.append(f"- 事件类型 {a.event_type or '—'} ｜ 产业链 {a.industry_chain or '—'}")
        s_label = direction_info(a.short_term_score, strong)[0]
        l_label = direction_info(a.long_term_score, strong)[0]
        lines.append(f"- 短期 {a.short_term_score:+.1f}（{s_label}）｜ "
                     f"长期 {a.long_term_score:+.1f}（{l_label}）｜ "
                     f"置信度 {a.confidence:.0%}")
        lines.append(f"- 受益 {_fmt_targets(a.beneficiaries) or '—'}")
        lines.append(f"- 受损 {_fmt_targets(a.losers) or '—'}")
        lines.append(f"- 短期理由 {a.short_term_reason or '—'}｜ 长期理由 {a.long_term_reason or '—'}")
        lines.append("")
    return "\n".join(lines)
