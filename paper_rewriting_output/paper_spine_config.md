# PaperSpine 配置（2026-10-11，经用户选项卡确认）
| 字段 | 取值 | 来源 |
|---|---|---|
| workflow | build_from_materials（无既有稿，依据项目文档与结果构建） | 默认规则 |
| scene | journal（期刊实证论文体例） | 用户选择 |
| tier | pro（6 篇目标场景范例 + 6 篇前沿范例） | 用户选择 |
| output_language | zh | 中文课程论文 |
| target_name | 量化交易课程论文，融合数字经济、科技金融视角 | 用户说明 |
| word_output | docx（另附 LaTeX 源码与 Markdown） | 用户选择 |
| reference_mode | local_first（项目文档、ELKDL 原文、课程论文材料优先，联网补充并核实） | 默认 |
| citation_target_count | 20（终稿引用约 20–30 篇；候选库 58 篇全部核实） | 默认值，依据材料说明 |
特别要求：见 JSON 的 special_requirements。intake 未弹出外部终端窗口，改用 Claude Code 选项卡完成（skill 允许宿主可靠时使用结构化提问）。
