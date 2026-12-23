"""Automatic labels do not repeat a label that the user gave."""

import pytest

from tikzfigure import Node, TikzFigure
from tikzfigure.core.scope import Scope


def _prebuilt_scope(fig):
    scope = Scope()
    scope.add_scope().add_node(0, 0, label="node3")
    fig.add(scope)


def _with_block(fig):
    with fig.scope():
        fig.add_node(0, 0, label="node3")


GIVEN = {
    "add_node": lambda fig: fig.add_node(0, 0, label="node3"),
    "add_node by name": lambda fig: fig.add_node("node3"),
    "add": lambda fig: fig.add(Node(0, 0, label="node3")),
    "existing node": lambda fig: fig.add_node(Node(0, 0, label="node3")),
    "add_copy": lambda fig: fig.add_copy(Node(0, 0), label="node3"),
    "coordinate": lambda fig: fig.add_coordinate("node3", 0, 0),
    "matrix": lambda fig: fig.add_matrix([["a"]], label="node3"),
    "fit": lambda fig: fig.add_fit([(fig.add_node(label="a"))], label="node3"),
    "scope": lambda fig: fig.add_scope().add_node(0, 0, label="node3"),
    "scope add": lambda fig: fig.add_scope().add(Node(0, 0, label="node3")),
    "scope coordinate": lambda fig: fig.add_scope().add_coordinate("node3", 0, 0),
    "loop": lambda fig: fig.add_loop("i", [1]).add_node(0, 0, label="node3"),
    "prebuilt scope": _prebuilt_scope,
    "with block": _with_block,
    "relative": lambda fig: fig.add_node(label="a").right_of(label="node3"),
}


@pytest.mark.parametrize("give", GIVEN.values(), ids=GIVEN)
@pytest.mark.parametrize("restored", [False, True], ids=["built", "copied"])
def test_given_label_is_not_repeated(give, restored):
    fig = TikzFigure()
    give(fig)
    if restored:
        fig = fig.copy()
    assert [fig.add_node(1, 1).label, fig.add_node(2, 2).label] == ["node4", "node5"]


def test_path_between_a_given_and_an_automatic_label():
    fig = TikzFigure()
    a = fig.add_node(0, 0, label="node1")
    b = fig.add_node(1, 1)
    fig.draw([a, b])
    assert r"\draw (node1) to (node2);" in str(fig)


@pytest.mark.parametrize("label", ["node", "nodeA", "node-1", "node_1", "Node7", "a"])
def test_other_labels_do_not_count(label):
    fig = TikzFigure()
    fig.add_node(0, 0, label=label)
    assert fig.add_node(1, 1).label == "node1"
