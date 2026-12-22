"""The cause of a LaTeX error is in the exception of every way to compile."""

import shutil

import pytest

from tikzfigure import TikzFigure
from tikzfigure.core.figure_export import _latex_errors

LONG_KEY = "nosuchkey" * 12


def _raw(code: str) -> TikzFigure:
    fig = TikzFigure()
    fig.add_raw(code)
    return fig


def _package() -> TikzFigure:
    fig = TikzFigure(document_setup=r"\usepackage{nosuchpackage}")
    fig.node(0, 0, content="A")
    return fig


# figure, what its message names
CASES = {
    "command": (_raw(r"\node {\nosuchcommand};"), r"\nosuchcommand"),
    "package": (_package(), "nosuchpackage.sty"),
    "key": (_raw(r"\draw[nosuchkey=3] (0,0) -- (1,1);"), "/tikz/nosuchkey"),
    # longer than TeX's output line
    "long key": (_raw(rf"\draw[{LONG_KEY}=3] (0,0) -- (1,1);"), f"/tikz/{LONG_KEY}"),
    # the first error that TeX reports is a consequence of the brace
    "brace": (_raw(r"\node {A;"), "Missing } inserted"),
}


def _compile_pdf(fig, tmp_path):
    fig.compile_pdf(tmp_path / "out.pdf")


def _savefig_png(fig, tmp_path):
    pytest.importorskip("pymupdf")
    fig.savefig(tmp_path / "out.png")


def _show(backend, module):
    def show(fig, tmp_path):
        pytest.importorskip(module)
        fig.show(backend=backend)

    return show


@pytest.mark.latex
@pytest.mark.skipif(shutil.which("pdflatex") is None, reason="pdflatex not installed")
@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize(
    "compile_figure",
    [
        pytest.param(_compile_pdf, id="compile_pdf"),
        pytest.param(_savefig_png, id="savefig_png"),
        pytest.param(_show("matplotlib", "matplotlib"), id="show_matplotlib"),
        pytest.param(_show("system", "pymupdf"), id="show_system"),
        pytest.param(_show("pillow", "PIL"), id="show_pillow"),
    ],
)
def test_error_names_the_cause(case, compile_figure, tmp_path, monkeypatch):
    # show() does nothing under pytest
    monkeypatch.delenv("PYTEST_CURRENT_TEST")
    monkeypatch.delenv("tikzfigure_NO_SHOW", raising=False)
    fig, cause = CASES[case]
    with pytest.raises(RuntimeError) as excinfo:
        compile_figure(fig, tmp_path)
    assert cause in str(excinfo.value)


def test_latex_errors_stop_at_the_source_line():
    output = "start\n! One.\ncontext\nl.3 abc\n        def\nnoise\n! Two.\n! Three.\n"
    assert _latex_errors(output) == (
        "! One.\ncontext\nl.3 abc\n        def\n\n! Two.\n\n! Three."
    )
    assert _latex_errors(output, max_errors=1).endswith("def")
    assert _latex_errors("no error") == ""
