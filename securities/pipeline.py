from typing import List, Dict, Any

from securities.models import NewsEvent
from securities.storage import Storage
from securities.scoring import rank_events
from securities.analysis import analyze_event
from securities.dedup import dedup_events


def run_pipeline(raw_events: List[NewsEvent], db: Storage, llm,
                 config: Dict[str, Any], kb: Dict[str, Any]) -> None:
    """抓到的事件 → v2 打分 → 跨源去重 → 入库 → 对 Top N 中尚未解析的调 LLM 解析。"""
    ranked = rank_events(raw_events, kb)
    th = (config or {}).get("thresholds", {})
    days = int(th.get("dedup_window_days", 3))
    sim = float(th.get("sim_threshold", 0.75))
    fresh, source_updates = dedup_events(
        ranked, db.get_recent_events(days=days), sim_threshold=sim)
    for event_id, merged in source_updates:
        db.update_event_source(event_id, merged)
    db.save_events(fresh)

    stored = db.get_events()
    top_n = int(config.get("top_n", 8))
    for event in stored[:top_n]:
        if db.get_analysis_for_event(event.id) is not None:
            continue
        analysis = analyze_event(event, llm, evidence=event.score_detail)
        db.save_analysis(analysis)


def refresh_data(db: Storage, llm, config: Dict[str, Any], kb: Dict[str, Any],
                 fetch=None) -> int:
    """一键刷新入口：抓取 → 去重 → 入库 → Top N 解析。供 app 刷新按钮调用。

    返回本次抓取的原始事件条数。fetch 默认 crawler.fetch_all（跑时才碰网络），
    db/llm/fetch 均可注入假对象以便单测。异常向上抛出，由调用方（app 按钮）兜底提示。
    """
    if fetch is None:
        from securities.crawler import fetch_all
        enabled = _enabled_sources(config)
        fetch = lambda: fetch_all(enabled=enabled)
    events = fetch()
    run_pipeline(events, db, llm, config, kb)
    return len(events)


def _enabled_sources(config: Dict[str, Any]):
    """读 config['sources']（形如 {源名: true/false}）→ 启用的源名集合。

    缺省该项、或全部为 true 时返回 None（= 抓全部，保持旧行为）；
    显式关掉某些源时返回剩余启用集合，供 crawler.fetch_all(enabled=...) 过滤。
    """
    sources = (config or {}).get("sources")
    if not isinstance(sources, dict):
        return None
    enabled = {name for name, on in sources.items() if on}
    return enabled if enabled != set(sources) else None


def load_config_kb():
    """读 config/ 下的打分配置与知识库，main 与 app 共用。"""
    import yaml
    from securities.scoring import load_knowledge_base
    with open("config/scoring.yaml", encoding="utf-8") as f:
        config = yaml.safe_load(f)
    kb = load_knowledge_base("config/knowledge_base.yaml")
    return config, kb


def main():
    """命令行入口：真实抓取 + 真实 DeepSeek。读 .env 配置。"""
    from dotenv import load_dotenv
    from securities.llm_client import LLMClient

    load_dotenv()
    config, kb = load_config_kb()

    db = Storage("securities.db")
    db.init_db()
    llm = LLMClient()
    n = refresh_data(db, llm, config, kb)
    from securities.crawler import _FETCHER_REGISTRY
    enabled = _enabled_sources(config)
    src_count = len(_FETCHER_REGISTRY) if enabled is None else len(enabled)
    print(f"完成：{src_count} 源共抓取 {n} 条（入库前去重），已对 Top {config.get('top_n')} 解析。")


if __name__ == "__main__":
    main()
