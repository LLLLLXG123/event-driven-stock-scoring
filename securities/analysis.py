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
    "short_term_score(短期情绪影响, -5到5), short_term_reason(该分的一句话理由), "
    "long_term_score(长期趋势影响, -5到5), long_term_reason(该分的一句话理由), "
    "confidence(置信度, 0到1)。"
    "code填6位股票代码, 不确定就留空字符串。务必输出合法JSON。\n"
    "打分标准——short_term_score 指未来1-5个交易日的情绪面影响："
    "±4~5=全市场级重大事件且超预期；±2~3=行业级明确影响；±1=个股级或影响有限；0=无方向。"
    "long_term_score 看行业/公司基本面与中长期趋势是否被实质改变，量级标准同短期。"
    "confidence 综合信息明确性与影响逻辑直接性：政策正式落地且传导逻辑直接≥0.8，"
    "传闻、征求意见或传导链条间接≤0.5。"
)


def format_evidence(evidence: Optional[Dict]) -> str:
    """把评分证据链转成一段给 LLM 的提示文字。无证据返回空串。"""
    if not evidence:
        return ""
    # 只取打分维度；跳过 _ 开头的元数据键（如 C3 注入的 _timeliness，无 label/word 等字段）
    parts = [f"{v['label']}={v['word']}（{v['tier']}档，命中{v['where']}）"
             for k, v in evidence.items() if not k.startswith("_")]
    return "规则打分依据：" + "；".join(parts) if parts else ""


def build_messages(event: NewsEvent, evidence: Optional[Dict] = None) -> List[Dict[str, str]]:
    user = f"新闻标题：{event.title}\n新闻内容：{event.content}\n来源：{event.source}"
    ev_text = format_evidence(evidence)
    if ev_text:
        user += f"\n{ev_text}\n以上是规则系统从新闻中识别出的关键信号，供你参考校准。"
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


def analyze_event(event: NewsEvent, llm, now: Optional[str] = None,
                  evidence: Optional[Dict] = None) -> Analysis:
    assert event.id is not None, "只解析已入库事件"
    if now is None:
        now = datetime.now().isoformat(timespec="seconds")
    raw = llm.chat(build_messages(event, evidence=evidence))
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
        short_term_reason=str(d.get("short_term_reason", "")),
        long_term_reason=str(d.get("long_term_reason", "")),
        raw_llm=raw,
        created_at=now,
    )
