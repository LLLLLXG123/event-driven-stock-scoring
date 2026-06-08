import json
import re
from datetime import datetime
from typing import List, Dict, Optional

from securities.models import NewsEvent, Analysis

_SYSTEM = (
    "你是资深A股行业研究员。读用户给的财经新闻，分析它对股市的影响，"
    "只输出一个JSON对象，不要多余文字。字段："
    "event_type(事件类型), industry_chain(受影响产业链, 用箭头连接), "
    "beneficiaries(受益标的数组, 每个含name/code/reason), "
    "losers(受损标的数组, 同结构), "
    "short_term_score(短期情绪影响, -5到5的数字), "
    "long_term_score(长期趋势影响, -5到5的数字), "
    "confidence(你的置信度, 0到1)。"
    "code填6位股票代码, 不确定就留空字符串。务必输出合法JSON。"
)


def build_messages(event: NewsEvent) -> List[Dict[str, str]]:
    user = f"新闻标题：{event.title}\n新闻内容：{event.content}\n来源：{event.source}"
    return [
        {"role": "system", "content": _SYSTEM},
        {"role": "user", "content": user},
    ]


def parse_response(text: str) -> Dict:
    """从模型输出里抽出第一个 JSON 对象并解析。失败抛 ValueError。"""
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError(f"响应中找不到JSON: {text[:200]}")
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError as e:
        raise ValueError(f"JSON解析失败: {e}; 原文: {text[:200]}")


def analyze_event(event: NewsEvent, llm, now: Optional[str] = None) -> Analysis:
    if now is None:
        now = datetime.now().isoformat(timespec="seconds")
    raw = llm.chat(build_messages(event))
    d = parse_response(raw)
    return Analysis(
        event_id=event.id,
        event_type=d.get("event_type", ""),
        industry_chain=d.get("industry_chain", ""),
        beneficiaries=d.get("beneficiaries", []),
        losers=d.get("losers", []),
        short_term_score=float(d.get("short_term_score", 0)),
        long_term_score=float(d.get("long_term_score", 0)),
        confidence=float(d.get("confidence", 0)),
        raw_llm=raw,
        created_at=now,
    )
