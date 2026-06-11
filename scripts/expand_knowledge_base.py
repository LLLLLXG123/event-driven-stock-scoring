"""一次性词库扩展：对每个维度×档位，用 DeepSeek few-shot 生成候选词，
再独立回判候选词的档位，两轮一致才收录（论文 ELKDL 投票机制的单模型简化版）。

用法（项目根目录，需已配 .env）：
    python -m scripts.expand_knowledge_base
跑完后用 git diff config/knowledge_base.yaml 人工抽查，删掉不合理的词再提交。
"""
import json
import re

GEN_PROMPT = (
    '你是财经新闻语言专家。我在为"{dim_label}"维度的"{tier_name}"档位扩充词库，'
    "该档位的词在财经新闻中语义类别/强度一致。\n"
    "示例词：{words}\n"
    "请生成 {n} 个财经新闻中常见、与示例词同档位的中文词或短语（不要重复示例词），"
    '只输出 JSON 数组，如 ["词1", "词2"]。'
)

JUDGE_PROMPT = (
    '维度"{dim_label}"有以下档位：\n{tier_lines}\n'
    '词语"{word}"在财经新闻语境中属于哪一档？只输出档位名称，无法判断输出"无法判断"。'
)


def parse_json_array(text):
    m = re.search(r"\[.*\]", text, re.DOTALL)
    if not m:
        raise ValueError(f"找不到JSON数组: {text[:100]}")
    return json.loads(m.group(0))


def generate_candidates(llm, dim_label, tier, n=15):
    prompt = GEN_PROMPT.format(dim_label=dim_label, tier_name=tier["name"],
                               words="、".join(tier["words"]), n=n)
    raw = llm.chat([{"role": "user", "content": prompt}])
    return [w.strip() for w in parse_json_array(raw) if w.strip()]


def judge_tier(llm, dim_label, tiers, word):
    tier_lines = "\n".join(
        f"- {t['name']}：示例 {'、'.join(t['words'][:5])}" for t in tiers)
    prompt = JUDGE_PROMPT.format(dim_label=dim_label, tier_lines=tier_lines, word=word)
    return llm.chat([{"role": "user", "content": prompt}]).strip()


def expand_dimension(llm, dim):
    """就地扩充 dim 的各档词表，返回 {档名: [新收录词]}。"""
    existing = {w for t in dim["tiers"] for w in t["words"]}
    added = {}
    for tier in dim["tiers"]:
        accepted = []
        for w in generate_candidates(llm, dim["label"], tier):
            if w in existing:
                continue
            if judge_tier(llm, dim["label"], dim["tiers"], w) == tier["name"]:
                accepted.append(w)
                existing.add(w)
        tier["words"].extend(accepted)
        added[tier["name"]] = accepted
    return added


def main():
    import yaml
    from dotenv import load_dotenv
    from securities.llm_client import LLMClient
    from securities.scoring import validate_knowledge_base

    load_dotenv()
    path = "config/knowledge_base.yaml"
    with open(path, encoding="utf-8") as f:
        kb = yaml.safe_load(f)
    llm = LLMClient()
    for key, dim in kb["dimensions"].items():
        for tname, ws in expand_dimension(llm, dim).items():
            print(f"{dim['label']}/{tname}: 新增 {len(ws)} 个 -> {ws}")
    validate_knowledge_base(kb)
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump(kb, f, allow_unicode=True, sort_keys=False)
    print(f"已写回 {path}，请 git diff 抽查后提交。")


if __name__ == "__main__":
    main()
