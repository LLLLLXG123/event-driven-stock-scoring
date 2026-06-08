from typing import List, Dict, Any

from securities.models import NewsEvent


def score_event(event: NewsEvent, config: Dict[str, Any]) -> float:
    score = float(config.get("base_score", 1.0))
    score += float(config.get("source_weights", {}).get(event.source, 0.0))
    text = f"{event.title} {event.content}"
    for kw, w in config.get("keyword_weights", {}).items():
        if kw in text:
            score += float(w)
    return score


def rank_events(events: List[NewsEvent], config: Dict[str, Any]) -> List[NewsEvent]:
    for e in events:
        e.score = score_event(e, config)
    return sorted(events, key=lambda e: e.score, reverse=True)
