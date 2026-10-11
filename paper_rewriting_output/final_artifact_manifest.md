# Final Artifact Manifest（2026-10-11）
## 终稿
| 文件 | 说明 |
|---|---|
| final_paper/paper.docx | Word 版课程论文初稿（约 1.6 万字，图 5 张、表 7 张、公式 2 个）；word_guard 结果为 PASS |
| final_paper/main.tex | LaTeX 源码（ctexart，需 xelatex；本机未编译，见 latex_report.md） |
| final_paper/paper.md | Markdown 版（便于 GitHub 浏览与后续修改） |
| final_paper/figures/ | 图 1–5 与公式图片；图由 make_figures.py 从数据库与已登记数字生成 |
| final_paper/make_figures.py、build_outputs.py | 图表生成与格式转换脚本，可重复运行 |
## 过程产出物（PaperSpine）
config、source_map、reference_materials/source_index、research_dossier、exemplar_learning_dossier、style_profile、sota_gap_map、motivation_options_after_research、confirmed_motivation（用户选 A）、citation_support_bank、source_inventory、material_inventory、evidence_bank、claim_register、figure_asset_map、section_blueprints、writing_rationale_matrix、integrity_audit、latex_report、word_report。
## 审计状态
| 检查 | 结果 |
|---|---|
| integrity_audit（PaperSpine 硬性门槛） | 无 BLOCKER：产出物齐全、44 行推理达标、主张与证据关联完整；2 个警告均为误报（判据中的"p < 0.05"阈值；参考文献题名中的 "Clearly"） |
| word_guard | PASS |
| latex_guard | 0 错误 0 警告 |
| artifact_check（更严格的内容检查） | 仍有提示：① 写作矩阵约 25 行单行推理少于 320 字（四类锚点齐全，按"不为凑字数注水"原则未再扩写）；② 引用候选库 58 条、近三年 15 条，低于"60 条、80% 近年"的默认要求（理由见库首说明）；③ 8 条经典文献缺少本次核实过的 DOI 或链接，未编造 |
| 多代理结构化评审 | **未执行**：该步骤要求派 3 个独立子代理，本环境规定子代理须经用户明确要求才可使用；需要时可另行启动 |
## 交稿前需要用户处理
1. 填写作者姓名（文中占位"［姓名］"），确认本门课的格式与字数要求。
2. 姜富伟等（2021）、游家兴和吴静（2012）、姜富伟等（2021，《金融研究》）三篇只核实到书目信息，正文只引用其题意层面；如需引用具体结论，请在知网核对原文。
3. 如需 PDF：用 Overleaf（XeLaTeX）或本地 TeX 编译 main.tex，或直接用 Word 另存为 PDF。
