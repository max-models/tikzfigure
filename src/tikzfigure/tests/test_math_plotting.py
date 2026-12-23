import shutil
from pathlib import Path

import pytest

from tikzfigure import TikzFigure, colors
from tikzfigure.core.declared_function import DeclaredFunction
from tikzfigure.core.plot import TikzPlot
from tikzfigure.math import Var, cos, exp, func, ln, sin
from tikzfigure.parser import parse_tikz

pdflatex = pytest.mark.skipif(
    shutil.which("pdflatex") is None, reason="pdflatex not installed"
)


def test_tikz_plot_renders_regular_function():
    plot = TikzPlot(
        x=sin(Var("x")),
        variable="x",
        domain=(-180, 180),
        samples=80,
        smooth=True,
        options=[colors.red],
    )

    assert plot.to_tikz() == (
        "\\draw[red, smooth, variable=\\x, domain=-180:180, samples=80] "
        "plot ({\\x}, {sin(\\x)});\n"
    )


def test_figure_round_trips_declared_functions_and_expression_plots():
    fig = TikzFigure()
    fig.variable("scale", 1.25)
    arcth = fig.declare_function(
        "arcth",
        "x",
        0.5 * ln((1 + Var("x")) / (1 - Var("x"))),
    )
    th = fig.declare_function(
        "th",
        "x",
        (1 - exp(-2 * Var("x"))) / (1 + exp(-2 * Var("x"))),
    )

    theta = Var("theta")

    with fig.loop("r", [0, 1, 2]) as r:
        fig.plot(
            Var("scale") * arcth(th(r) * cos(theta)),
            Var("scale") * arcth(th(r) * sin(theta)),
            variable="theta",
            domain=(0, 360),
            samples=100,
            smooth=True,
            options=[colors.Azure4],
        )

    data = fig.to_dict()
    restored = TikzFigure.from_dict(data)
    tikz = restored.generate_tikz()

    assert restored.generate_tikz() == fig.generate_tikz()
    assert "\\pgfkeys{/pgf/declare function={arcth(\\x) =" in tikz
    assert "\\pgfkeys{/pgf/declare function={th(\\x) =" in tikz
    assert "\\foreach \\r in {0,1,2}{" in tikz
    assert (
        "\\draw[Azure4, smooth, variable=\\theta, domain=0:360, samples=100] plot "
        "({(\\scale * arcth((th(\\r) * cos(\\theta))))}, "
        "{(\\scale * arcth((th(\\r) * sin(\\theta))))});"
    ) in tikz


def test_math_func_helper_builds_custom_calls():
    assert str(func("arcth", Var("x"))) == "arcth(\\x)"
    assert str(exp(Var("y"))) == "exp(\\y)"


def test_declared_function_is_callable_and_func_accepts_it():
    fig = TikzFigure()
    th = fig.declare_function(
        "th",
        "x",
        (1 - exp(-2 * Var("x"))) / (1 + exp(-2 * Var("x"))),
    )

    assert str(th(Var("x"))) == "th(\\x)"
    assert str(func(th, Var("x"))) == "th(\\x)"


def test_declared_function_validates_argument_count():
    fig = TikzFigure()
    th = fig.declare_function("th", "x", Var("x"))

    try:
        th()
    except ValueError as exc:
        assert "expects 1 argument" in str(exc)
    else:
        raise AssertionError(
            "DeclaredFunction should reject the wrong number of arguments."
        )


def declared(names: list[str], body: str) -> tuple[TikzFigure, DeclaredFunction]:
    fig = TikzFigure()
    fig.add_node(0, 0, content="O")
    return fig, fig.declare_function("k", names, body)


def position(fig: TikzFigure, word: str, path: Path) -> float:
    """How far right of ``O`` a text is drawn, in cm."""
    pymupdf = pytest.importorskip("pymupdf")
    fig.compile_pdf(path)
    with pymupdf.open(path) as pdf:
        words = {item[4]: (item[0] + item[2]) / 2 for item in pdf[0].get_text("words")}
    return (words[word] - words["O"]) * 2.54 / 72


@pytest.mark.latex
@pdflatex
@pytest.mark.parametrize(
    ("names", "body", "values", "expected"),
    [
        ([], "3", [], 3),
        (["x", "y"], r"\x+2*\y", [1, 2], 5),
        (["x", "y", "z"], r"\x+2*\y+4*\z", [1, 2, 0.5], 7),
    ],
)
def test_functions_take_any_number_of_arguments(
    names, body, values, expected, tmp_path
) -> None:
    fig, k = declared(names, body)
    texts = [f"k({sep.join(map(str, values))})" for sep in (",", ", ")]
    for call in [k(*values), func("k", *values), *(texts if values else ["k"])]:
        copy = fig.copy()
        copy.add_node(call, 0, content="K")
        found = position(copy, "K", tmp_path / "a.pdf")
        assert found == pytest.approx(expected, abs=0.05), call


def test_functions_of_two_arguments_are_parsed_back() -> None:
    fig, _ = declared(["x", "y"], r"\x+\y")
    (function,) = parse_tikz(fig.generate_tikz()).figure.declared_functions
    assert (function.args, function.body) == (["x", "y"], r"\x+\y")
