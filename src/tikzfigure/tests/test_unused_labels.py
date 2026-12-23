"""The automatic label of a node is printed only if something may refer to it."""

import re
import shutil

import pytest

from tikzfigure import Node, TikzFigure
from tikzfigure.codegen import run_generated_code
from tikzfigure.core.scope import Scope
from tikzfigure.parser import parse_tikz


def two_nodes(**options) -> TikzFigure:
    fig = TikzFigure(**options)
    fig.add_node(0, 0, content="A")
    fig.add_node(3, 0, content="B")
    return fig


def named_nodes(fig: TikzFigure) -> list[str]:
    """The names that the TikZ code gives to its nodes."""
    return re.findall(r"\\node(?:\[.*\])? \(([^)]*)\)", fig.generate_tikz())


def test_no_label() -> None:
    fig = TikzFigure()
    fig.add_node(content="A")
    node = fig.add_node(1, 2, content="B", fill="red")
    code = fig.generate_tikz()
    assert r"\node {A};" in code
    assert r"\node[fill=red] at ({1}, {2}) {B};" in code
    assert node.label == "node1"


REFERS_TO_NODE0 = {
    "path": lambda fig: fig.draw([fig.layers.get_nodes()[0], (1, 1)]),
    "path in a scope": lambda fig: fig.add_scope().add_raw(r"\draw (node0) -- (1,1);"),
    "anchor": lambda fig: fig.draw(["node0.north", (1, 1)]),
    "relative node": lambda fig: fig.add_node(right_of="node0", label="c"),
    "by a method": lambda fig: fig.layers.get_nodes()[0].below_of(label="c"),
    "option": lambda fig: fig.add_node(options=["right=2cm of node0"], label="c"),
    "fit": lambda fig: fig.add_fit(["node0"], label="c"),
    "spy": lambda fig: fig.spy(on=fig.layers.get_nodes()[0], at=(2, 2)),
    "matrix": lambda fig: fig.add_matrix(
        [["1"]], label="m", options="matrix of nodes"
    ).arrow((1, 1), "node0"),
    "coordinate": lambda fig: fig.add_coordinate("c", at="$(node0)!0.5!(1,1)$"),
    "raw": lambda fig: fig.add_raw(r"\draw (node0.east) -- (1, 1);"),
    "style": lambda fig: fig.add_style("beside", right="1cm of node0"),
}


@pytest.mark.parametrize("refer", REFERS_TO_NODE0.values(), ids=REFERS_TO_NODE0.keys())
def test_label_with_a_reference(refer) -> None:
    fig = two_nodes()
    refer(fig)
    names = named_nodes(fig)
    assert "node0" in names and "node1" not in names


@pytest.mark.latex
@pytest.mark.skipif(shutil.which("pdflatex") is None, reason="pdflatex not installed")
@pytest.mark.parametrize("refer", REFERS_TO_NODE0.values(), ids=REFERS_TO_NODE0.keys())
def test_label_with_a_reference_compiles(refer, tmp_path) -> None:
    fig = two_nodes()
    fig.usetikzlibrary("positioning", "calc")
    refer(fig)
    fig.compile_pdf(tmp_path / "a.pdf")


HIDDEN = {
    "loop": r"\foreach \i in {0,1} \draw (node\i) -- (1,1);",
    "braces": r"\foreach \i in {0,1} \draw (node{\i}) -- (1,1);",
    "tens": r"\foreach \i in {0,1} \draw (node1\i) -- (1,1);",
    "option": r"\foreach \i in {0,1} \node[right=of node{\i}] {};",
    "macro": r"\def\link#1{\draw (node#1) -- (1,1);} \link{0}",
    "text": r"\newcommand{\n}{node} \draw (\n0) -- (1,1);",
    "list": r"\foreach \n in {node0,...,node9} \draw (\n) -- (1,1);",
    "list with dots": r"\foreach \n in {node0, \dots, node9} \draw (\n) -- (1,1);",
    "end of a list": r"\foreach \p in {x, node1} \draw (\p0) -- (1,1);",
    "parts": r"\foreach \a/\b in {node/0,node/1} \draw (\a\b) -- (1,1);",
    "parts turned round": r"\foreach \b/\a in {0/node,1/node} \draw (\a\b) -- (1,1);",
    "own package": r"\usepackage{mylinks}\link{0}",
    "own library": r"\usetikzlibrary{mylinks}\link{0}",
    "file": r"\input{arrows}",
}


@pytest.mark.parametrize("code", HIDDEN.values(), ids=HIDDEN.keys())
@pytest.mark.parametrize("in_setup", [False, True], ids=["raw", "setup"])
def test_all_labels_if_a_reference_cannot_be_read(code: str, in_setup: bool) -> None:
    fig = two_nodes(document_setup=code if in_setup else None)
    if not in_setup:
        fig.add_raw(code)
    assert named_nodes(fig) == ["node0", "node1"]


def test_all_labels_with_a_package_of_the_user() -> None:
    assert named_nodes(two_nodes(extra_packages=["mylinks"])) == ["node0", "node1"]
    fig = two_nodes()
    fig.usetikzlibrary("mylinks")
    assert named_nodes(fig) == ["node0", "node1"]


def test_known_packages() -> None:
    fig = two_nodes(extra_packages=["amsmath", "pgfplots"])
    fig.usetikzlibrary("calc", "automata")
    assert named_nodes(fig) == []


@pytest.mark.parametrize(
    "code", ["\\draw (node%\n0) -- (1,1);", "\\draw (no% x\n  de0) -- (1,1);"]
)
def test_name_split_by_a_comment(code: str) -> None:
    fig = two_nodes()
    fig.add_raw(code)
    assert named_nodes(fig) == ["node0"]


@pytest.mark.parametrize("setup", ["remember picture", "name prefix=a-"])
def test_all_labels_with_picture_option(setup: str) -> None:
    assert named_nodes(two_nodes(figure_setup=setup)) == ["node0", "node1"]


@pytest.mark.parametrize(
    "code",
    [
        r"\draw (0,0) -- (1,1) node[above] {A};",
        r"\draw (0,0) -- (1,1) node{$x$};",
        r"\path (0,0) node {A} -- (1,1);",
        r"\includegraphics{a}",
        r"\tikzset{every node/.style={draw}}",
    ],
)
def test_other_nodes_are_no_reference(code: str) -> None:
    fig = two_nodes()
    fig.add_raw(code)
    assert named_nodes(fig) == []


def test_a_longer_number_is_another_label() -> None:
    fig = two_nodes()
    fig.add_node(0, 0, label="node10")
    fig.draw(["node10", (1, 1)])
    assert named_nodes(fig) == ["node10"]


@pytest.mark.parametrize("label", ["a", "node0", "node7"])
def test_label_of_the_user_is_printed(label: str) -> None:
    fig = TikzFigure()
    fig.add_node(0, 0, label=label)
    fig.add(Node(0, 0, label=f"{label}b"))
    assert named_nodes(fig) == [label, f"{label}b"]
    assert named_nodes(fig.copy()) == [label, f"{label}b"]


def test_label_that_is_not_like_an_automatic_one() -> None:
    data = Node(0, 0, label="a").to_dict() | {"user_supplied_label": False}
    fig = TikzFigure()
    fig.draw([fig.add_node(Node.from_dict(data)), (1, 1)])
    assert named_nodes(fig) == ["a"]


def test_empty_label() -> None:
    fig = TikzFigure()
    fig.add_node(0, 0, label="", content="A")
    fig.add_scope().add_node(1, 1, content="B")
    assert "()" not in fig.generate_tikz()


def test_added_and_copied_nodes() -> None:
    fig = TikzFigure()
    node = Node(0, 0)
    fig.add(node)
    fig.add_copy(node)
    fig.add_scope().add(Scope(items=[Node(1, 1)]))
    assert named_nodes(fig) == []
    fig.draw([node, (1, 1)])
    assert named_nodes(fig) == ["node0"]
    assert fig.copy() == fig


def test_several_layers() -> None:
    fig = two_nodes()
    a = fig.add_node(1, 1, layer=2)
    fig.draw([a, (0, 0)], layer=1)
    assert named_nodes(fig) == ["node2"]


def test_subfigures() -> None:
    fig = TikzFigure(rows=1, cols=2)
    for _ in range(2):
        subfigure = fig.add_subfigure()
        subfigure.add_node(0, 0)
        subfigure.add_node(1, 1)
    assert named_nodes(fig) == []
    subfigure.draw(["node0", (1, 1)])
    assert set(named_nodes(fig)) == {"node0"}


def test_subfigure_with_a_macro_of_the_figure() -> None:
    fig = TikzFigure(
        rows=1,
        cols=1,
        document_setup=r"\newcommand{\link}[1]{\draw (node#1) -- (1,1);}",
    )
    subfigure = fig.add_subfigure()
    subfigure.add_node(0, 0)
    subfigure.add_raw(r"\link{0}")
    assert named_nodes(fig) == ["node0"]


def test_node_alone_keeps_its_label() -> None:
    fig = two_nodes()
    fig.generate_tikz()
    assert fig.layers.get_nodes()[0].to_tikz() == "\\node (node0) at ({0}, {0}) {A};\n"


@pytest.mark.parametrize("refer", REFERS_TO_NODE0.values(), ids=REFERS_TO_NODE0.keys())
def test_parsing_gives_the_same_code(refer) -> None:
    fig = two_nodes()
    refer(fig)
    code = fig.generate_tikz()
    parsed = parse_tikz(code).figure.generate_tikz()
    assert "".join(parsed.split()) == "".join(code.split())


def test_parsing_a_text_with_a_free_label() -> None:
    fig = TikzFigure()
    fig.add_node(0, 0, content="see node3")
    fig.add_node(1, 0, content="B")
    fig.draw([fig.add_node(2, 0, content="C"), (1, 1)])
    code = fig.generate_tikz()
    assert named_nodes(fig) == ["node2"]
    assert parse_tikz(code).figure.generate_tikz() == code


def test_python_code_leaves_the_label_out() -> None:
    code = two_nodes().to_python(header=False)
    assert "label" not in code
    assert "add_node(0, 0, content='A')" in code


@pytest.mark.parametrize("by_constructor", [False, True])
def test_python_code_does_not_repeat_a_label(by_constructor: bool, monkeypatch) -> None:
    fig = TikzFigure()
    fig.layers.add_layer(1)
    a = fig.add_node(0, 0, content="A", layer=2)
    fig.draw([a, (1, 1)], layer=2)
    fig.add_node(1, 1, content="B", layer=1)  # first in the Python code
    if by_constructor:
        monkeypatch.setattr(
            "tikzfigure.codegen._FigureCodegen._call_reproduces", lambda *args: False
        )
    code = fig.to_python()
    assert ("import Node" in code) == by_constructor
    assert named_nodes(run_generated_code(code)) == named_nodes(fig) == ["node0"]
