"""Spies in 3D figures with several layers."""

import pytest

from tikzfigure import TikzFigure
from tikzfigure.tests.test_mixed_grid import pdflatex
from tikzfigure.tests.test_spy_layers import drawn


@pytest.mark.latex
@pdflatex
@pytest.mark.parametrize("plot", [False, True])
@pytest.mark.parametrize("on", ["a", (0, 0, 0)])
def test_a_spy_in_a_3d_figure_with_layers(plot, on, tmp_path) -> None:
    fig = TikzFigure(ndim=3)
    if plot:
        fig.plot3d([0, 1], [0, 1], [0, 1])
    fig.add_node(0, 0, 0, content="A", label="a")
    fig.add_node(1, 1, 1, content="B", layer=1)
    fig.spy(on, at=(1, 0, 0), size="1cm", magnification=2)
    texts = drawn(fig, tmp_path / "a.pdf")
    assert sorted(texts) == [("A", 10), ("A", 20), ("B", 10)]
