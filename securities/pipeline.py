from typing import List, Dict, Any

from securities.models import NewsEvent
from securities.storage import Storage
from securities.scoring import rank_events
from securities.analysis import analyze_event


def run_pipeline(raw_events: List[NewsEvent], db: Storage, llm,
                 config: Dict[str, Any], kb: Dict[str, Any]) -> None:
    """抓到的事件 → v2 打分 → 入库 → 对 Top N 中尚未解析的调 LLM 解析并入库。"""
    ranked = rank_events(raw_events, kb)
    db.save_events(ranked)

    stored = db.get_events()
    top_n = int(config.get("top_n", 8))
    for event in stored[:top_n]:
        if db.get_analysis_for_event(event.id) is not None:
            continue
        analysis = analyze_event(event, llm, evidence=event.score_detail)
        db.save_analysis(analysis)


def main():
    """命令行入口：真实抓取 + 真实 DeepSeek。读 .env 配置。"""
    import yaml
    from dotenv import load_dotenv
    from securities.crawler import fetch_eastmoney
    from securities.llm_client import LLMClient

    load_dotenv()
    with open("config/scoring.yaml", encoding="utf-8") as f:
        config = yaml.safe_load(f)
    from securities.scoring import load_knowledge_base
    kb = load_knowledge_base("config/knowledge_base.yaml")

    db = Storage("securities.db")
    db.init_db()
    llm = LLMClient()
    events = fetch_eastmoney()
    run_pipeline(events, db, llm, config, kb)
    print(f"完成：抓取 {len(events)} 条，已对 Top {config.get('top_n')} 解析。")


if __name__ == "__main__":
    main()
