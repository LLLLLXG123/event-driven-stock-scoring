"""把 final_paper/paper.md 转成 Word（paper.docx）与 LaTeX 源码（main.tex）。

用法（任意目录）：python3 build_outputs.py
- Word：python-docx 生成；公式用 matplotlib mathtext 渲染成 PNG 插入；正文宋体/Times New Roman 小四，1.5 倍行距。
- LaTeX：ctexart + xelatex（本机无 TeX，未经编译验证，见 latex_report.md）。
"""

from __future__ import annotations

import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
MD = (HERE / "paper.md").read_text(encoding="utf-8")
EQ_DIR = HERE / "figures"
EQ_DIR.mkdir(exist_ok=True)


# ---------------------------------------------------------------- 解析
def blocks(md: str):
    """把 Markdown 切成块：('h1'|'h2'|'h3', text) / ('p', text) / ('eq', tex) / ('table', rows) / ('img', alt, path)。"""
    lines = md.split("\n")
    i = 0
    while i < len(lines):
        ln = lines[i]
        if not ln.strip():
            i += 1
            continue
        if ln.startswith("$$"):
            tex = ln.strip().strip("$")
            yield ("eq", tex)
            i += 1
            continue
        m = re.match(r"^(#{1,3}) (.*)$", ln)
        if m:
            yield ("h" + str(len(m.group(1))), m.group(2).strip())
            i += 1
            continue
        m = re.match(r"^!\[(.*?)\]\((.*?)\)$", ln.strip())
        if m:
            yield ("img", m.group(1), m.group(2))
            i += 1
            continue
        if ln.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", lines[i].strip())[1:-1]]
                if not all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            yield ("table", rows)
            continue
        yield ("p", ln.strip())
        i += 1


# ---------------------------------------------------------------- 公式图片
def render_eq(tex: str, name: str) -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig = plt.figure(figsize=(0.01, 0.01))
    fig.text(0, 0, f"${tex}$", fontsize=15)
    out = EQ_DIR / f"{name}.png"
    fig.savefig(out, dpi=220, bbox_inches="tight", pad_inches=0.05, transparent=True)
    plt.close(fig)
    return out


# ---------------------------------------------------------------- Word
def build_docx() -> Path:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt

    doc = Document()
    sec = doc.sections[0]
    sec.left_margin = sec.right_margin = Cm(2.5)

    def set_font(run, size=None, bold=None, east="宋体", west="Times New Roman"):
        run.font.name = west
        run._element.rPr.rFonts.set(qn("w:eastAsia"), east)
        if size:
            run.font.size = Pt(size)
        if bold is not None:
            run.bold = bold

    st = doc.styles["Normal"]
    st.font.name = "Times New Roman"
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    st.font.size = Pt(12)
    st.paragraph_format.line_spacing = 1.5
    for hs, size in [("Heading 1", 14), ("Heading 2", 12), ("Heading 3", 12)]:
        h = doc.styles[hs]
        h.font.name = "Times New Roman"
        h.element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
        h.font.size = Pt(size)
        h.font.bold = True
        h.font.color.rgb = None

    def add_rich(par, text, size=None):
        # **粗体** 与 `代码`
        for part in re.split(r"(\*\*.+?\*\*|`.+?`)", text):
            if not part:
                continue
            if part.startswith("**"):
                set_font(par.add_run(part[2:-2]), size=size, bold=True)
            elif part.startswith("`"):
                r = par.add_run(part[1:-1])
                set_font(r, size=size, west="Consolas", east="宋体")
            else:
                set_font(par.add_run(part), size=size)

    eq_n = 0
    first_h1 = True
    in_refs = False
    for b in blocks(MD):
        kind = b[0]
        if kind == "h1" and first_h1:
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            set_font(p.add_run(b[1]), size=16, bold=True, east="黑体")
            first_h1 = False
        elif kind in ("h1", "h2"):
            in_refs = b[1].startswith("参考文献")
            doc.add_heading(b[1], level=1)
        elif kind == "h3":
            doc.add_heading(b[1], level=2)
        elif kind == "eq":
            eq_n += 1
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.add_run().add_picture(str(render_eq(b[1], f"eq{eq_n}")), height=Cm(1.4 if "frac" in b[1] else 0.9))
        elif kind == "img":
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.add_run().add_picture(str(HERE / b[2]), width=Cm(15.5))
        elif kind == "table":
            rows = b[1]
            t = doc.add_table(rows=len(rows), cols=len(rows[0]))
            t.style = "Table Grid"
            for r_i, row in enumerate(rows):
                for c_i, cell in enumerate(row):
                    c = t.cell(r_i, c_i)
                    c.text = ""
                    par = c.paragraphs[0]
                    par.paragraph_format.line_spacing = 1.0
                    add_rich(par, cell.replace("**", ""), size=9)
                    if r_i == 0:
                        for run in par.runs:
                            run.bold = True
            doc.add_paragraph()
        else:
            text = b[1]
            p = doc.add_paragraph()
            if re.match(r"^\*\*表 \d", text):              # 表题居中
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                add_rich(p, text, size=10.5)
            elif text.startswith("注："):
                add_rich(p, text, size=9)
            elif in_refs:
                p.paragraph_format.line_spacing = 1.15
                p.paragraph_format.left_indent = Cm(0.74)
                p.paragraph_format.first_line_indent = Cm(-0.74)
                add_rich(p, text, size=10.5)
            elif text.startswith("**摘要**") or text.startswith("**关键词**") or text.startswith("**JEL") \
                    or text.startswith("**作者**"):
                add_rich(p, text, size=10.5)
            else:
                p.paragraph_format.first_line_indent = Cm(0.85)
                add_rich(p, text)
    out = HERE / "paper.docx"
    doc.save(out)
    return out


# ---------------------------------------------------------------- LaTeX
_SYM = {"ρ": r"$\rho$", "σ": r"$\sigma$", "β": r"$\beta$", "α": r"$\alpha$", "γ": r"$\gamma$",
        "η": r"$\eta$", "×": r"$\times$", "≥": r"$\geq$", "≤": r"$\leq$", "≈": r"$\approx$",
        "−": r"$-$", "²": r"$^{2}$", "→": r"$\rightarrow$", "⁻¹²": r"$^{-12}$", "⁻¹³": r"$^{-13}$",
        "⁻⁵": r"$^{-5}$", "⁻⁴": r"$^{-4}$", "≠": r"$\neq$"}


def tex_escape(s: str) -> str:
    s = s.replace("\\|", "|")
    out = []
    for part in re.split(r"(\*\*.+?\*\*|`.+?`)", s):
        if not part:
            continue
        bold = part.startswith("**")
        code = part.startswith("`")
        body = part[2:-2] if bold else part[1:-1] if code else part
        body = (body.replace("\\", r"\textbackslash{}").replace("&", r"\&").replace("%", r"\%")
                .replace("#", r"\#").replace("_", r"\_").replace("{", r"\{").replace("}", r"\}")
                .replace("~", r"\textasciitilde{}").replace("^", r"\textasciicircum{}").replace("$", r"\$"))
        body = body.replace(r"\textbackslash\{\}", r"\textbackslash{}")
        body = body.replace(r"\textasciitilde\{\}", r"\textasciitilde{}").replace(r"\textasciicircum\{\}", r"\textasciicircum{}")
        for k in sorted(_SYM, key=len, reverse=True):
            body = body.replace(k, _SYM[k])
        out.append(r"\textbf{" + body + "}" if bold else r"\texttt{" + body + "}" if code else body)
    return "".join(out)


def build_tex() -> Path:
    head = r"""\documentclass[UTF8,a4paper,zihao=-4]{ctexart}
\usepackage{amsmath,booktabs,graphicx,tabularx,array,caption}
\usepackage[margin=2.5cm]{geometry}
\usepackage[hidelinks]{hyperref}
\linespread{1.5}
\renewcommand{\arraystretch}{1.15}
\newcolumntype{Y}{>{\raggedright\arraybackslash}X}
\begin{document}
"""
    body = []
    title_done = False
    for b in blocks(MD):
        kind = b[0]
        if kind == "h1" and not title_done:
            main, _, sub = b[1].partition("——")
            body.append(r"\begin{center}{\zihao{3}\heiti " + tex_escape(main) + r"}\\[4pt]{\zihao{4}——" + tex_escape(sub) + r"}\end{center}")
            title_done = True
        elif kind == "h2":
            name = re.sub(r"^\d+\s+", "", b[1])
            star = "*" if name.startswith("参考文献") or name.startswith("附录") else ""
            body.append(rf"\section{star}{{{tex_escape(name)}}}")
        elif kind == "h3":
            body.append(rf"\subsection{{{tex_escape(re.sub(r'^[\d.]+\s+', '', b[1]))}}}")
        elif kind == "eq":
            body.append(r"\begin{equation}" + b[1] + r"\end{equation}")
        elif kind == "img":
            body.append(r"\begin{figure}[htbp]\centering\includegraphics[width=\linewidth]{" + b[2] + r"}\end{figure}")
        elif kind == "table":
            rows = b[1]
            spec = "Y" * len(rows[0])          # 全部列可换行，避免长单元格撑出版心
            t = [r"\begin{table}[htbp]\centering\small", r"\begin{tabularx}{\linewidth}{" + spec + "}", r"\toprule"]
            for r_i, row in enumerate(rows):
                t.append(" & ".join(tex_escape(c.replace("**", "")) for c in row) + r" \\")
                if r_i == 0:
                    t.append(r"\midrule")
            t += [r"\bottomrule", r"\end{tabularx}", r"\end{table}"]
            body.append("\n".join(t))
        else:
            text = b[1]
            if re.match(r"^\*\*表 \d", text):
                body.append(r"\begin{center}" + tex_escape(text) + r"\end{center}")
            elif text.startswith("[") and re.match(r"^\[\d+\]", text):
                body.append(r"\noindent\hangindent=2em " + tex_escape(text) + r"\par")
            else:
                body.append(tex_escape(text) + "\n")
    out = HERE / "main.tex"
    out.write_text(head + "\n".join(body) + "\n\\end{document}\n", encoding="utf-8")
    return out


if __name__ == "__main__":
    print("Word:", build_docx())
    print("LaTeX:", build_tex())
