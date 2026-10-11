# Source Map（材料溯源表）
本文所有数字只来自下列项目材料；论文中每个统计量都应能在此表中找到出处。路径相对于项目根目录 `E:\python code\securities`。
| ID | 材料 | 位置 | 内容 | 用于 |
|---|---|---|---|---|
| S1 | 理论前提修订稿 | docs/2026-10-10-评分体系理论前提修订稿.md §0–§9 | 构念（事前显著性 P×K）、辅助理论、D1–D7、效度框架、H1–H7 预注册、文献 | 理论框架、假设 |
| S2 | 同上 §5.2–§5.3 | 同上 | M2 一期再诊断（8 次快照、5 个交易日、ICC、DEFF）、权重敏感性 | 背景、稳健性 |
| S3 | 同上 §10 | 同上 | M2′ 结果（H2/H3/H6/H7） | 实证结果 |
| S4 | 同上 §11–§12 | 同上 | M2″ 预注册与结果（发布方板块映射） | 实证结果 |
| S5 | 同上 §13–§14 | 同上 | M2c 预注册与结果（孤立高分事件） | 实证结果 |
| S6 | 同上 §15 | 同上 | 可迁移性结论与五条解释、四项改造 | 讨论 |
| S7 | 同上 §16–§18 | 同上 | 持续抓取、冻结约定、新颖度预注册与结果（H9/H10） | 实证结果、讨论 |
| S8 | 同上 §19–§20 | 同上 | 评分 v3 预注册与结果（C1–C3、消融、事后诊断） | 实证结果、讨论 |
| S9 | ELKDL 拆解与路线 | docs/2026-07-10-评分体系效度论证-ELKDL论文拆解与验证路线.md | ELKDL 五环论证、V1–V4、EMH 关系 | 文献、方法迁移 |
| S10 | 方法论之夜总结 | docs/2026-07-11-方法论之夜总结与待研究问题.md | M0–M2 一期动机与结果 | 研究过程 |
| S11 | M1 实现计划与结果 | docs/plans/2026-07-10-M1-V2已知群组检验-实现计划.md | n=200 盲标、ρ=0.465、分组统计、倒挂 | 实证结果 |
| S12 | M2 一期实现计划与结果 | docs/plans/2026-07-10-M2-事件研究-实现计划.md | n=133、三个 Spearman、健全性检验 | 研究过程 |
| S13 | 评分体系 v2 设计 | docs/2026-06-12-评分体系v2-知识库分维度打分-设计.md | 四维度、档位、公式、证据链、词库构建 | 方法 |
| S14 | 评分标准 | docs/2026-06-10-评分与权重标准.md | 两层评分（显著性 vs AI 方向） | 方法 |
| S15 | 知识库 | config/knowledge_base.yaml（v2，冻结于 258fefa）；config/knowledge_base_v3.yaml | 维度权重、档分、词表 | 方法、附录 |
| S16 | 复现脚本 | scripts/theory_diagnostics.py, m2prime_event_study.py, m2c_clean_window.py, m2n_novelty.py, eval_score_v3.py, backfill_eastmoney.py, compute_novelty.py, compute_score_v3.py, daily_fetch.py | 全部检验的可复现代码 | 方法、附录 |
| S17 | 验证数据 | validation/m1_labels.csv, m2pp_bk_etf.csv, em_bk_names.json, novelty_idf.json, m2_cache/ | 标注、映射、冻结 IDF、行情缓存 | 方法、附录 |
| S18 | 提交记录（预注册时间线） | git log（feature/v1） | 预注册先于运行：bee3b93（§6，M2′）→ 98d7ae7（M2′ 结果）；931bc74 + f42ec8c（M2″）→ e7f8c4a；b88dfaa（M2c）→ 1e42e26；857200c（§17）→ 0241eba；6896d3a（§19）→ 0da84bb | 研究设计可信度 |
| S19 | 课程论文材料（用户既往课程） | Desktop/计量经济学结课个人论文/课程论文材料.docx | 课程论文体例期待：研究背景→数据→方法→样本外评估→图表说明→总结 | research_dossier |
| S20 | ELKDL 原文 | Desktop/智慧同城化网络构建/资料/精读的六篇文章/基于知识增强大模型的政策模糊性测度方法研究_冯迅.pdf | 被迁移的方法 | 文献、范例 |
| S21 | PMC 政策量化原文 | 同上/基于PMC指数模型的教育数字化政策量化评价_丁宝根.pdf | 数字化政策的文本量化评价 | 数字经济视角、范例 |
| S22 | Goyal, Welch & Zafirov (2024) | Desktop/计量经济学结课个人论文/RFS-2024-A Comprehensive 2022 Look at the Empirical Performance of Equity Premium Prediction.pdf | 对已发表可预测性的系统再检验 | 前沿范例（再检验精神） |
