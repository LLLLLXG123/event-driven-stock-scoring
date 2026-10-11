from dataclasses import dataclass
from typing import Optional, List, Dict, Any


@dataclass
class NewsEvent:
    title: str
    content: str
    source: str
    url: str
    publish_time: str          # ISO 字符串
    fetched_at: Optional[str]  # ISO 字符串；旧库脏数据可能为 NULL
    score: float = 0.0
    score_detail: Optional[Dict[str, Any]] = None   # 评分证据链，见设计文档 §5
    id: Optional[int] = None
    # 发布方标注的关联证券/板块代码（东财 stockList，如 "1.600519"、"90.BK0481"）；
    # 与标题词典相互独立的映射来源，见理论修订稿 R3 / D2。无则 None。
    related_codes: Optional[List[str]] = None
    # 新颖度 ∈ [0,1]：1 − 与此前 5 天库内新闻的最大文本相似度（§17，离线批算回写）。未算为 None。
    novelty: Optional[float] = None


@dataclass
class Analysis:
    event_id: int
    event_type: str
    industry_chain: str
    beneficiaries: List[Dict[str, Any]]   # [{"name","code","reason"}]
    losers: List[Dict[str, Any]]
    short_term_score: float               # -5..5
    long_term_score: float                # -5..5
    confidence: float                     # 0..1
    raw_llm: str
    created_at: str
    short_term_reason: str = ""           # AI 对短期分的一句话理由
    long_term_reason: str = ""            # AI 对长期分的一句话理由
    id: Optional[int] = None
