"""The preamble loads only what the figure uses, and all that it uses."""

import shutil
import subprocess

import pytest

from tikzfigure import TikzFigure
from tikzfigure.core.latex_packages import find_requirements
from tikzfigure.parser import parse_tikz

needs_pdflatex = pytest.mark.skipif(
    shutil.which("pdflatex") is None, reason="pdflatex not installed"
)


def _raw(code: str, **kwargs) -> TikzFigure:
    fig = TikzFigure(**kwargs)
    fig.add_raw(code)
    return fig


def _with_library(code: str, library: str) -> TikzFigure:
    fig = _raw(code)
    fig.usetikzlibrary(library)
    return fig


def _nodes_and_lines() -> TikzFigure:
    fig = TikzFigure()
    a = fig.node(-1, 0, content="A", fill="red!40!black")
    b = fig.node(2, 1, content="B")
    fig.draw([a, b, (3, -1)], line_width=2)
    return fig


def _styled_tip() -> TikzFigure:
    fig = TikzFigure()
    fig.add_style("flow", options=["-Stealth"])
    fig.draw([(0, 0), (1, 1)], options=["flow"])
    return fig


def _axis(**kwargs) -> TikzFigure:
    fig = TikzFigure(**kwargs)
    fig.axis2d().add_plot([0, 1], [0, 1])
    return fig


def _group() -> TikzFigure:
    fig = TikzFigure(figsize=(12, 5))
    for width in (0.4, 0.4):
        fig.subfigure_axis(width=width).add_plot([0, 1], [0, 1])
    return fig


def _midpoint() -> TikzFigure:
    fig = _nodes_and_lines()
    fig.add_coordinate("mid", at="$(node0)!0.5!(node1)$")
    return fig


def _package(name: str) -> TikzFigure:
    fig = _nodes_and_lines()
    fig.add_package(name)
    return fig


def _preamble(fig: TikzFigure) -> str:
    return fig.generate_standalone().split("\\begin{document}")[0]


def _libraries(fig: TikzFigure) -> list[str]:
    lines = [x for x in _preamble(fig).splitlines() if x.startswith("\\usetikz")]
    return lines[0].partition("{")[2].rstrip("}").split(",") if lines else []


def test_nodes_and_lines_need_only_tikz():
    preamble = _preamble(_nodes_and_lines())
    assert "pgfplots" not in preamble
    assert "arrows.meta" not in preamble
    assert "\\usetikzlibrary" not in preamble
    assert "\\usepackage{tikz}" in preamble


# figure, libraries it needs; none of them needs pgfplots
WITHOUT_PGFPLOTS = {
    "arrow": (_raw(r"\draw[->] (0,0) -- (1,1);"), {"arrows.meta"}),
    "bar": (_raw(r"\draw[|-|] (0,0) -- (1,1);"), {"arrows.meta"}),
    "raw tip": (_raw(r"\draw[-Stealth] (0,0) -- (1,1);"), {"arrows.meta"}),
    "alias": (_raw(r"\draw[-Parenthesis] (0,0) -- (1,1);"), {"arrows.meta"}),
    "tip command": (
        _raw(r"\pgfsetarrowsend{to}\draw (0,0) -- (1,1);"),
        {"arrows.meta"},
    ),
    "new tip": (
        _raw(r"\tikzset{my/.tip={stealth}}\draw[-my] (0,0) -- (1,1);"),
        {"arrows.meta"},
    ),
    "tip options": (
        _raw(r"\draw[-{stealth[length=5mm]}] (0,0) -- (1,1);"),
        {"arrows.meta"},
    ),
    "tip in a style": (_styled_tip(), {"arrows.meta"}),
    "tip in the setup": (
        _raw(
            r"\draw[flow] (0,0) -- (1,1);",
            document_setup=r"\tikzset{flow/.style={-Latex}}",
        ),
        {"arrows.meta"},
    ),
    "tip in the options": (
        _raw(r"\draw[flow] (0,0) -- (1,1);", figure_setup="flow/.style={-Kite}"),
        {"arrows.meta"},
    ),
    "calc": (_raw(r"\draw (0,0) -- ($(1,1)+(1,0)$);"), {"calc"}),
    "calc coordinate": (_midpoint(), {"calc"}),
    "calc shift": (_raw(r"\draw (0,0) -- ([xshift=1cm]$(1,1)+(1,0)$);"), {"calc"}),
    "calc in braces": (
        _raw(r"\draw (0,1) -- (0,1 |- {$(1,1)+(1,0)$});"),
        {"arrows.meta", "calc"},
    ),
    "calc after nested options": (
        _raw(r"\draw (0,0) -- ([label={[red]above:a}]$(1,1)+(1,0)$);"),
        {"calc"},
    ),
    "calc after a comment": (
        _raw("\\draw (0,0) -- (%\n$(1,1)+(1,0)$);"),
        {"calc"},
    ),
    "let": (
        _raw(r"\draw let \p1 = (1,2) in (0,0) -- (\x1,\y1);"),
        {"calc"},
    ),
    "snake": (
        _raw(r"\draw[decorate, decoration=snake] (0,0) -- (2,0);"),
        {"decorations.pathmorphing", "decorations.pathreplacing"},
    ),
    "brace": (
        _raw(r"\draw[decorate, decoration={brace}] (0,0) -- (2,0);"),
        {"decorations.pathmorphing", "decorations.pathreplacing"},
    ),
    "mark": (
        _raw(r"\draw plot[mark=square*] coordinates {(0,0) (1,1)};"),
        {"plotmarks"},
    ),
    "fpu": (
        _raw(r"\pgfkeys{/pgf/fpu=true}\pgfkeys{/pgf/fpu=false}\draw (0,0) -- (1,1);"),
        {"fpu"},
    ),
    "fpu macro": (
        _raw(
            r"\pgfmathfloatparsenumber{12}\edef\A{\pgfmathresult}"
            r"\pgfmathfloatadd{\A}{\A}"
        ),
        {"fpu"},
    ),
    # arrows that TikZ and its libraries draw by themselves
    "loop": (
        _raw(r"\node (a) {A}; \draw (a) to[loop above] (a);"),
        {"arrows.meta"},
    ),
    "automata": (
        _with_library(r"\node[state,initial] {q};", "automata"),
        {"arrows.meta", "automata"},
    ),
    "petri": (
        _with_library(
            r"\node[place] (p) {}; \node[transition] at (2,0) {} edge [pre] (p);",
            "petri",
        ),
        {"arrows.meta", "petri"},
    ),
    "library in the setup": (
        _raw(
            r"\node[state,initial] {q};",
            document_setup=r"\usetikzlibrary{automata}",
        ),
        {"arrows.meta"},
    ),
    "library without arrows": (
        _with_library(r"\node[diamond, draw] {A};", "shapes.geometric"),
        {"shapes.geometric"},
    ),
    "known package": (_package("amsmath"), set()),
}

WITH_PGFPLOTS = {
    "axis": _axis(),
    "group": _group(),
    "3d": TikzFigure(ndim=3),
    "raw axis": _raw(r"\begin{axis}\addplot {x};\end{axis}"),
    "raw semilog axis": _raw(
        r"\begin{semilogyaxis}\addplot {exp(x)};\end{semilogyaxis}"
    ),
    "raw group": _raw(
        r"\begin{groupplot}[group style={group size=1 by 1}]"
        r"\nextgroupplot \addplot {x};\end{groupplot}"
    ),
    "setup": _raw(r"\draw (0,0) -- (1,1);", document_setup=r"\pgfplotsset{width=5cm}"),
    # requested, or not decidable
    "requested": _package("pgfplots"),
    "unknown package": _package("tikz-cd"),
    "unknown package in the setup": _raw(
        r"\draw (0,0) -- (1,1);",
        document_setup=r"\usepackage[leqno]{amsmath}\usepackage{bm,tikz-cd}",
    ),
    "raw input": _raw(r"\input{null.tex}"),
    "input": _raw(r"\draw (0,0) -- (1,1);", document_setup=r"\input{null.tex}"),
}


@pytest.mark.parametrize("name", WITHOUT_PGFPLOTS)
def test_libraries_without_pgfplots(name):
    fig, libraries = WITHOUT_PGFPLOTS[name]
    assert set(_libraries(fig)) == libraries
    assert "pgfplots" not in _preamble(fig)


@pytest.mark.parametrize("name", WITH_PGFPLOTS)
def test_pgfplots_is_loaded_once(name):
    preamble = _preamble(WITH_PGFPLOTS[name])
    assert preamble.count("\\usepackage{pgfplots}") == 1
    assert "\\pgfplotsset{compat=newest}\n\\usepgfplotslibrary{groupplots}" in preamble
    assert "arrows.meta" in _libraries(WITH_PGFPLOTS[name])


@pytest.mark.parametrize(
    "source",
    [
        r"\addplot {x};",
        r"\nextgroupplot",
        r"\begin{polaraxis}",
        r"\begin{smithchart}",
        r"\axis",
        "colormap name=viridis",
        "(axis cs:1,2)",
        r"\usepackage[option]{mystyle}",
        r"\RequirePackage{mystyle}",
        r"\RequirePackageWithOptions{mystyle}",
        r"\usepackage[a={[b]}]{mystyle}",
        "\\usepackage%\n{mystyle}",
        r"\usetikzlibrary{calc, mylib}",
        r"\usetikzlibrary[mylib]",
        r"\usepgflibrary{mylib}",
        r"\include{file}",
        r"\import{folder}{file}",
        r"\subimport{folder}{file}",
        r"\InputIfFileExists{file}{}{}",
        r"\@input{file}",
        r"\csname draw\endcsname",
        r"\makeatletter",
    ],
)
def test_source_that_needs_pgfplots(source):
    assert find_requirements(source).pgfplots


@pytest.mark.parametrize(
    "source",
    [
        r"\includegraphics{a.png}",
        r"\usepackage[leqno]{amsmath, bm}",
        r"\usetikzlibrary{calc, positioning}",
        "",
    ],
)
def test_source_that_needs_only_tikz(source):
    assert find_requirements(source) == (False, [])


@pytest.mark.parametrize("library", ["mylib", "mylib, calc"])
def test_unknown_library_loads_everything(library):
    assert find_requirements("", libraries=[library]).pgfplots


@pytest.mark.parametrize("source", ["[|-to]", "[to-|]", "[-to, x/.tip=to]"])
def test_source_with_an_arrow(source):
    assert find_requirements(source).libraries == ["arrows.meta"]


def test_arrow_in_the_source_and_in_a_library():
    assert find_requirements("[->]", libraries=["automata"]).libraries == [
        "arrows.meta"
    ]


def test_the_setup_comes_after_pgfplots():
    preamble = _preamble(WITH_PGFPLOTS["setup"])
    assert preamble.index("compat=newest") < preamble.index("width=5cm")


def test_requested_libraries_are_not_repeated():
    fig = _raw(r"\draw[->] (0,0) -- ($(1,1)+(1,0)$);")
    fig.usetikzlibrary("calc", "positioning")
    assert _libraries(fig) == ["arrows.meta", "calc", "positioning"]


def test_generating_does_not_change_the_figure():
    fig = _axis()
    fig.generate_standalone()
    assert fig.extra_packages is None


def _compile(fig: TikzFigure, tmp_path) -> None:
    fig.compile_pdf(tmp_path / "out.pdf")
    assert (tmp_path / "out.pdf").exists()


@pytest.mark.latex
@needs_pdflatex
@pytest.mark.parametrize("name", [*WITHOUT_PGFPLOTS, *WITH_PGFPLOTS])
def test_compiles(name, tmp_path):
    fig = WITH_PGFPLOTS[name] if name in WITH_PGFPLOTS else WITHOUT_PGFPLOTS[name][0]
    _compile(fig, tmp_path)


@pytest.mark.latex
@needs_pdflatex
def test_parsed_document_that_uses_pgfplots_for_its_libraries(tmp_path):
    source = r"""\documentclass{standalone}
\usepackage{pgfplots}
\usepgfplotslibrary{groupplots}
\begin{document}
\begin{tikzpicture}
\coordinate (a) at (0,0);
\draw[decorate, decoration=brace] (a) -- ($(a)+(2,0)$);
\end{tikzpicture}
\end{document}
"""
    (tmp_path / "source.tex").write_text(source)
    subprocess.run(
        ["pdflatex", "-halt-on-error", "source.tex"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )
    _compile(parse_tikz(source).figure, tmp_path)
