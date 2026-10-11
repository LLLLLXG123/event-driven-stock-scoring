# LaTeX Report
- 源文件：`final_paper/main.tex`（由 `final_paper/build_outputs.py` 从 `final_paper/paper.md` 生成），文档类 `ctexart`，需用 **xelatex** 编译（中文）。
- 编译状态：**未编译**。本机（WSL）没有安装 TeX 发行版，也没有 pandoc，因此无法生成 PDF。
- 安全检查：PaperSpine `latex_guard.py` 结果为 0 错误、0 警告。
- 图：`\includegraphics{figures/*.png}`，路径相对于 main.tex；图中已含图题，因此未另加 `\caption`。
- 表：`tabularx` 全列自动换行，`booktabs` 三线表。
- 公式：两处 `equation` 环境，与 Markdown 原文一致。
- 参考文献：正文以"作者（年份）"引用，文末为手工 GB/T 7714 列表（未使用 BibTeX），因此没有 `\cite` 与 .bib 文件需要校验。
- 已知风险（编译时留意）：撇号字符 ′ ″（M2′、M2″）与少量拉丁扩展字母（ö、İ）依赖所选字体的字形覆盖；若出现缺字，可在导言区为西文指定 `\setmainfont{Times New Roman}`。
- 编译方法：在 `final_paper/` 目录执行 `xelatex main.tex` 两次；或上传到 Overleaf，选择 XeLaTeX 编译器。
