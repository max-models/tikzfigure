"""The figure environment is for a document, not for a figure compiled alone."""

import shutil

import pytest

from tikzfigure import TikzFigure

ARGUMENTS = {
    "label": {"label": "fig:a"},
    "description": {"description": "A node"},
    "both": {"label": "fig:a", "description": "A node"},
}


def _figure(**kwargs) -> TikzFigure:
    fig = TikzFigure(**kwargs)
    fig.add_node(0, 0, content="A")
    return fig


@pytest.mark.parametrize("arguments", ARGUMENTS.values(), ids=ARGUMENTS)
def test_only_generate_tikz_has_it(arguments):
    fig = _figure(**arguments)
    lines = fig.generate_tikz(skip_header=True).split()
    label = [r"\label{fig:a}"] if "label" in arguments else []
    picture = _figure().generate_tikz(skip_header=True).split()
    assert lines == [r"\begin{figure}", *picture, *label, r"\end{figure}"]
    assert fig.generate_standalone() == _figure().generate_standalone()


@pytest.mark.latex
@pytest.mark.skipif(shutil.which("pdflatex") is None, reason="pdflatex not installed")
@pytest.mark.parametrize("arguments", ARGUMENTS.values(), ids=ARGUMENTS)
def test_it_compiles(arguments, tmp_path):
    _figure(**arguments).compile_pdf(tmp_path / "a.pdf")
    assert (tmp_path / "a.pdf").read_bytes().startswith(b"%PDF")


@pytest.mark.latex
@pytest.mark.skipif(shutil.which("pdflatex") is None, reason="pdflatex not installed")
def test_subfigures_with_a_label_compile(tmp_path):
    fig = TikzFigure(label="fig:a", rows=1, cols=2)
    fig.subfigure_axis().add_plot([0, 1], [0, 1])
    fig.add_subfigure().add_node(0, 0, content="A")
    fig.compile_pdf(tmp_path / "a.pdf")
    assert (tmp_path / "a.pdf").read_bytes().startswith(b"%PDF")
