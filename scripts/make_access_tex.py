#!/usr/bin/env python3
"""Derive paper/paper_access.tex (IEEE Access template) from paper/paper.tex.

Only the document class, title block, abstract and keyword environments, and the biography are replaced; every
other line of the body is copied unchanged, so claims, tables and numbers cannot drift between the two layouts.
"""
import re
import sys
from pathlib import Path

PAPER = Path(__file__).resolve().parents[1] / "paper"

HEAD = r"""% IEEE Access submission layout, generated from paper.tex by scripts/make_access_tex.py. Do not edit by hand.
\documentclass{ieeeaccess}
\usepackage{cite}
\usepackage{amsmath,amssymb,amsfonts}
\usepackage{graphicx}
\usepackage{textcomp}
\usepackage{booktabs}
\usepackage[export]{adjustbox}
\usepackage{url}
\usepackage{xcolor}
\usepackage[hidelinks]{hyperref}
\makeatletter
\AtBeginDocument{\DeclareMathVersion{bold}
\SetSymbolFont{operators}{bold}{T1}{times}{b}{n}
\SetSymbolFont{NewLetters}{bold}{T1}{times}{b}{it}
\SetMathAlphabet{\mathrm}{bold}{T1}{times}{b}{n}
\SetMathAlphabet{\mathit}{bold}{T1}{times}{b}{it}
\SetMathAlphabet{\mathbf}{bold}{T1}{times}{b}{n}
\SetMathAlphabet{\mathtt}{bold}{OT1}{pcr}{b}{n}
\SetSymbolFont{symbols}{bold}{OMS}{cmsy}{b}{n}
\renewcommand\boldmath{\@nomath\boldmath\mathversion{bold}}}
% IEEE assigns the dates, DOI, volume and year on acceptance, so no sample value from the template is printed.
\let\access@doifont\doifont
\def\doifont{\access@doifont\futurelet\access@next\access@dropdoi}
\def\access@dropdoi{\ifx\access@next D\expandafter\access@gobbledoi\fi}
\def\access@gobbledoi Digital Object Identifier\space\@doi{}
\let\access@volfont\footervolfont
\def\footervolfont{\access@volfont\futurelet\access@next\access@dropvol}
\def\access@dropvol{\ifx\access@next V\expandafter\access@gobblevol\fi}
\def\access@gobblevol VOLUME\ \thevol, \theyear{}
\makeatother
\setlength{\emergencystretch}{3em}
\input{generated/macros.tex}
\input{generated/macros_v3.tex}
\graphicspath{{figures/}{../results/figures/}}

\begin{document}
\doi{}
"""

AUTHOR = r"""\author{\uppercase{Rahul Kurpad}\authorrefmark{1}}
\address[1]{Independent researcher (e-mail: rahul.kurpad@gmail.com; ORCID: 0009-0007-1478-9881)}

\markboth{Kurpad: Reservation-Based Deadline and Cost Dispatch for Render Farms}
{Kurpad: Reservation-Based Deadline and Cost Dispatch for Render Farms}

\corresp{Corresponding author: Rahul Kurpad (e-mail: rahul.kurpad@gmail.com).}
"""

BIO = r"""\begin{IEEEbiographynophoto}{Rahul Kurpad}
is an independent researcher. The research interests reflected in this article are cost-aware job scheduling, cloud cost accounting and reproducible simulation studies.
\end{IEEEbiographynophoto}

\EOD
"""


def build(src: str) -> str:
    title = re.search(r"\\title\{.*?\}\n", src, re.S).group(0)
    abstract = re.search(r"\\begin\{abstract\}.*?\\end\{abstract\}\n", src, re.S).group(0)
    kw = re.search(r"\\begin\{IEEEkeywords\}(.*?)\\end\{IEEEkeywords\}", src, re.S).group(1).strip()
    body = src[src.index("\\section{Introduction}"):src.index("\\bibliographystyle")]
    body = body.rstrip() + "\n"
    body = re.sub(r"\\texttt\{([^{}]*)\}",
                  lambda m: "\\texttt{" + m.group(1).replace("/", "/\\allowbreak{}").replace("\\_", "\\_\\allowbreak{}") + "}", body)
    out = (HEAD + "\n" + title + "\n" + AUTHOR + "\n" + abstract + "\n"
           + "\\begin{keywords}\n" + kw + "\n\\end{keywords}\n\n"
           + "\\titlepgskip=-21pt\n\n\\maketitle\n\n" + body
           + "\n\\bibliographystyle{IEEEtran}\n\\bibliography{references}\n\n" + BIO + "\n\\end{document}\n")
    return out


def main() -> int:
    out = build((PAPER / "paper.tex").read_text())
    (PAPER / "paper_access.tex").write_text(out)
    print("wrote paper/paper_access.tex")
    return 0


if __name__ == "__main__":
    sys.exit(main())
