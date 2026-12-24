"""Nodes placed beside another one by a method of that node."""

import copy
import pickle
import shutil

import pytest

from tikzfigure import Node, TikzFigure
from tikzfigure.core.loop import Loop
from tikzfigure.core.scope import Scope

DIRECTIONS = ["right_of", "left_of", "above_of", "below_of"]


def _body(fig: TikzFigure) -> str:
    return fig.generate_tikz().split("\\begin{tikzpicture}")[1]


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_same_tikz_as_add_node(direction):
    by_method = TikzFigure()
    n1 = by_method.add_node(content="A", label="n1")
    n2 = getattr(n1, direction)(content="B")

    by_option = TikzFigure()
    by_option.add_node(content="A", label="n1")
    by_option.add_node(content="B", **{direction: "n1"})

    assert by_method == by_option
    assert str(by_method) == str(by_option)
    assert f"{direction.replace('_', ' ')}=n1] {{B}};" in str(by_method)
    assert n2 is by_method.layers.get_node("node1")


def test_options_of_add_node():
    options = {
        "label": "b",
        "content": "B",
        "comment": "beside A",
        "options": "thick",
        "layer": 2,
        "fill": "red",
        "node_distance": "3cm",
        "signal_from": "west",
    }
    by_method = TikzFigure()
    by_method.add_node(label="a").below_of(**options)
    by_option = TikzFigure()
    by_option.add_node(label="a")
    by_option.add_node(below_of="a", **options)

    assert by_method == by_option
    assert str(by_method) == str(by_option)


def test_chain_of_nodes():
    fig = TikzFigure()
    last = fig.add_node(content="A")
    for content in "BCD":
        last = last.right_of(content=content)
    assert [node.label for node in fig.layers.get_nodes()] == [
        "node0",
        "node1",
        "node2",
        "node3",
    ]
    assert last.kwargs == {"right_of": "node2"}


def test_layer_is_the_one_the_node_was_added_to():
    fig = TikzFigure()
    added = Node(0, 0, label="a")
    fig.add(added, layer=3)  # the node itself still says layer 0
    fig.add_node(1, 1, label="b", layer="back").right_of(label="b2")
    added.right_of(label="a2")
    added.right_of(label="a3", layer=1)

    labels = {k: [n.label for n in v.items] for k, v in fig.layers.layers.items()}
    assert labels == {3: ["a", "a2"], "back": ["b", "b2"], 1: ["a3"]}


@pytest.mark.parametrize("add", ["add_scope", "add_loop", "add_spy_scope"])
def test_container(add):
    fig = TikzFigure()
    arguments = ("i", [1, 2]) if add == "add_loop" else ()
    outer = getattr(fig, add)(*arguments)
    inner = outer.add_loop("j", [1, 2]).add_scope()
    for place in (outer, inner):
        a = place.add_node(label=f"a{id(place)}")
        assert a.right_of(content="B") is place.items[-1]
        assert place.items[-1].label.startswith("node")
    assert len(outer.items) == 3 and len(inner.items) == 2


@pytest.mark.parametrize("container", ["scope", "loop"])
def test_open_with_block(container):
    fig = TikzFigure()
    outside = fig.add_node(label="outside")
    arguments = ("i", [1, 2]) if container == "loop" else ()
    with getattr(fig, container)(*arguments) as body:
        inside = fig.add_node(label="inside")
        outside.right_of(label="outside2")
        fig.add_node(label="inside2")
        with fig.scope() as other:
            inside.below_of(label="inside3")
            fig.add_node(label="other")
    inside.right_of(label="inside4")

    layer = fig.layers.layers[0].items
    assert [n.label for n in layer if isinstance(n, Node)] == ["outside", "outside2"]
    nodes = [n.label for n in body.items if isinstance(n, Node)]
    assert nodes == ["inside", "inside2", "inside3", "inside4"]
    assert [n.label for n in other.items] == ["other"]


@pytest.mark.parametrize("inner", ["scope", "loop"])
def test_nested_with_blocks_of_the_figure(inner):
    fig = TikzFigure()
    arguments = ("i", [1, 2]) if inner == "loop" else ()
    with fig.scope(), getattr(fig, inner)(*arguments) as body:
        a = body.add_node(label="a")
    # the automatic label comes from the figure
    assert a.right_of(content="B").label == "node0"
    assert [n.label for n in body.items] == ["a", "node0"]


@pytest.mark.parametrize("container", ["scope", "loop"])
def test_node_that_is_added_to_a_container(container):
    fig = TikzFigure()
    arguments = ("i", [1, 2]) if container == "loop" else ()
    body = getattr(fig, container)(*arguments)
    one, two, three = (Node(label=label) for label in "abc")
    body.add(one)
    body.add([two])
    body.add_node(three)
    for node in (one, two, three):
        assert node.right_of(content="B") is body.items[-1]
    assert [n.label for n in body.items] == [*"abc", "node0", "node1", "node2"]


def test_with_block_stays_open_after_an_error():
    fig = TikzFigure()
    a = fig.add_node(label="a")
    with fig.scope() as scope:
        with pytest.raises(TypeError):
            a.right_of(content="B", options=3)
        fig.add_node(label="b")
    assert [n.label for n in scope.items] == ["b"]


def test_container_that_is_added_later():
    scope = Scope()
    a = scope.add_node(label="a")
    assert a.right_of(label="b") is scope.items[1]

    loop = Loop("i", [1, 2])
    c = Node(label="c")
    loop.add([c, scope])
    fig = TikzFigure()
    fig.add(loop)
    assert c.right_of() is loop.items[-1]
    assert scope.items[1].right_of(content="C") is scope.items[-1]
    assert [loop.items[-1].label, scope.items[-1].label] == ["node0", "node1"]


@pytest.mark.parametrize(
    "restore, inner",
    [
        (lambda fig: fig.copy(), "loop"),
        (lambda fig: TikzFigure.from_dict(fig.to_dict()), "loop"),
        (lambda fig: TikzFigure.from_tikz_code(str(fig)), "loop"),
        (lambda fig: pickle.loads(pickle.dumps(fig)), "scope"),
    ],
    ids=["copy", "dict", "parser", "pickle"],
)
def test_restored_figure(restore, inner):
    fig = TikzFigure()
    fig.add_node(0, 0, label="a", content="A")
    arguments = ("i", [1, 2]) if inner == "loop" else ()
    with fig.scope() as scope, getattr(scope, inner)(*arguments):
        fig.add_node(1, 1, label="b", content="B")
    before = str(fig)

    restored = restore(fig)
    restored.layers.get_node("a").right_of(label="a2")
    restored.layers.get_node("b").right_of(label="b2")
    assert str(fig) == before

    fig.layers.get_node("a").right_of(label="a2")
    fig.layers.get_node("b").right_of(label="b2")
    assert _body(restored) == _body(fig)
    assert restored.copy() == restored
    # the automatic label comes from the figure
    assert restored.layers.get_node("b").below_of().label.startswith("node")


def test_node_without_figure():
    node = Node(0, 0, label="a")
    with pytest.raises(ValueError, match="in a figure"):
        node.right_of(content="B")

    fig = TikzFigure()
    fig.add(node)
    with pytest.raises(ValueError, match="in a figure"):
        node.copy().right_of(content="B")
    copied = fig.add_copy(node, label="c")
    assert [node.right_of(), copied.right_of()] == fig.layers.get_nodes()[-2:]


def test_node_without_label():
    fig = TikzFigure()
    a = fig.add_scope().add_node(content="A")
    b = a.right_of(content="B")
    assert (a.label, b.label, b.kwargs) == ("node0", "node1", {"right_of": "node0"})

    with pytest.raises(ValueError, match="label"):
        Scope().add_node(content="A").right_of(content="B")


def test_given_label_that_looks_automatic():
    fig = TikzFigure()
    a = fig.add_scope().add_node(label="node0")
    assert a.right_of().label == "node1"


@pytest.mark.parametrize("argument", ["x", "y", "z", *DIRECTIONS])
def test_contradicting_position(argument):
    fig = TikzFigure()
    a = fig.add_node(label="a")
    with pytest.raises(ValueError, match=f"does not take {argument}"):
        a.right_of(**{argument: "a"})
    assert len(fig.layers.get_nodes()) == 1


def test_last_figure_of_a_node():
    node = Node(0, 0, label="a")
    first, last = TikzFigure(), TikzFigure()
    first.add(node)
    last.add(node)
    node.right_of()
    assert [len(f.layers.get_nodes()) for f in (first, last)] == [1, 2]


def test_to_python_keeps_the_place():
    fig = TikzFigure()
    a = fig.add_node(0, 0, label="a")
    b = a.right_of(label="b")
    fig.draw([a, b])
    code = fig.to_python()
    assert "add_node(label='b', right_of='a')" in code
    b.right_of(label="c")
    assert [node.label for node in fig.layers.get_nodes()] == ["a", "b", "c"]


def test_repr_without_the_methods():
    fig = TikzFigure()
    a = fig.add_node(0, 0, label="a", content="A")
    assert repr(a) == "Node(x=0, y=0, label='a', content='A')"
    assert repr(a.right_of(label="b")) == "Node(label='b', right_of='a')"


@pytest.mark.skipif(shutil.which("pdflatex") is None, reason="needs pdflatex")
def test_distance_in_the_pdf(tmp_path):
    import pymupdf

    fig = TikzFigure()
    a = fig.add_node(0, 0, content="A")
    a.right_of(content="B", node_distance="3cm")
    a.above_of(content="C", node_distance="2cm")
    a.left_of(content="D")
    a.below_of(content="E")
    fig.compile_pdf(tmp_path / "nodes.pdf")

    with pymupdf.open(tmp_path / "nodes.pdf") as pdf:
        words = pdf[0].get_text("words")
    centre = {w[4]: ((w[0] + w[2]) / 2, (w[1] + w[3]) / 2) for w in words}
    cm = 72 / 2.54
    expected = {"B": (3, 0), "C": (0, 2), "D": (-1, 0), "E": (0, -1)}
    for name, (dx, dy) in expected.items():
        assert centre[name][0] - centre["A"][0] == pytest.approx(dx * cm, abs=0.5)
        assert centre["A"][1] - centre[name][1] == pytest.approx(dy * cm, abs=0.5)


@pytest.mark.parametrize("anchor", ["node0", "node2"])
def test_automatic_label_in_a_copy_is_new(anchor):
    fig = TikzFigure()
    fig.add_node(content="top")  # node0
    with fig.scope() as scope, scope.loop("i", [1, 2]):
        fig.add_node(content="A")  # node1
        fig.add_node(content="B")  # node2
    for restored in (fig.copy(), TikzFigure.from_dict(fig.to_dict())):
        node = restored.layers.get_node(anchor)
        assert node.right_of(content="new").label == "node3"
        assert restored.add_node().label == "node4"


DUPLICATES = {
    "copy": copy.copy,
    "deepcopy": copy.deepcopy,
    "pickle": lambda obj: pickle.loads(pickle.dumps(obj)),
}


@pytest.mark.parametrize("duplicate", DUPLICATES.values(), ids=DUPLICATES)
@pytest.mark.parametrize("inside", ["layer", "scope", "loop"])
def test_duplicate_of_a_node_is_in_no_figure(duplicate, inside):
    fig = TikzFigure()
    fig.add_loop("j", [1, 2])
    place = {
        "layer": lambda: fig,
        "scope": fig.add_scope,
        "loop": lambda: fig.add_loop("i", [1]),
    }[inside]()
    node = place.add_node(0, 0, label="a", content="A")
    twin = duplicate(node)
    assert twin == node
    with pytest.raises(ValueError, match="in a figure"):
        twin.right_of(content="B")
    assert b"TikzFigure" not in pickle.dumps(node)
    assert node.right_of(label="b") is fig.layers.get_node("b")


@pytest.mark.parametrize("name", ["deepcopy", "pickle"])
@pytest.mark.parametrize("part", ["figure", "layers", "scope"])
def test_duplicate_of_what_holds_the_nodes(name, part):
    fig = TikzFigure()
    outer = fig.add_node(0, 0, label="a")
    scope = fig.add_scope()
    inner = scope.add_scope().add_node(1, 1, label="b")
    before = str(fig)

    twin = DUPLICATES[name]({"figure": fig, "layers": fig.layers, "scope": scope}[part])
    get_node = twin.layers.get_node if part == "figure" else twin.get_node
    for label in ("a", "b"):
        node = get_node(label)
        assert node is not outer and node is not inner
        new = node.right_of(label=f"{label}2")
        assert get_node(f"{label}2") is new
    assert str(fig) == before


def test_layer_of_the_new_node_in_a_scope():
    fig = TikzFigure()
    with fig.scope(layer=3) as scope:
        a = fig.add_node(0, 0, label="a")
    assert a.right_of(label="b").layer == 3
    assert a.right_of(label="c", layer=7) is scope.items[-1]
    assert list(fig.layers.layers) == [3]


def _places(fig: TikzFigure, path) -> dict[str, list[tuple[float, float]]]:
    """The places of the words on the page in cm, from the first "A"."""
    import pymupdf

    fig.compile_pdf(path)
    with pymupdf.open(path) as pdf:
        words = pdf[0].get_text("words")
    cm = 72 / 2.54
    places: dict[str, list[tuple[float, float]]] = {}
    for x0, y0, x1, y1, text, *_ in words:
        places.setdefault(text, []).append(((x0 + x1) / 2 / cm, -(y0 + y1) / 2 / cm))
    x, y = min(places["A"])
    return {k: sorted((a - x, b - y) for a, b in v) for k, v in places.items()}


@pytest.mark.latex
@pytest.mark.skipif(shutil.which("pdflatex") is None, reason="needs pdflatex")
@pytest.mark.parametrize("copied", [False, True])
@pytest.mark.parametrize("target", ["node", "labelled", "coordinate"])
@pytest.mark.parametrize("container", ["figure", "scope", "loop"])
def test_a_place_beside_an_object(container, target, copied, tmp_path):
    fig = TikzFigure()
    place = fig
    if container == "scope":
        place = fig.add_scope(xshift="1cm")
    elif container == "loop":
        place = fig.add_loop("i", [0, 5])
    x = "\\i" if container == "loop" else 0
    label = {"label": "a"} if target == "labelled" else {}
    a = place.add_node(x, 0, content="A", **label)
    if target == "coordinate":
        a = place.add_coordinate("p", x, 0)
    names = dict(zip("BCDE", DIRECTIONS))
    for name, direction in names.items():
        place.add_node(content=name, node_distance="2cm", **{direction: a})
    fig = fig.copy() if copied else fig
    places = _places(fig, tmp_path / "a.pdf")
    expected = {"A": (0, 0), "B": (2, 0), "C": (-2, 0), "D": (0, 2), "E": (0, -2)}
    shifts = [0, 5] if container == "loop" else [0]
    for name, (dx, dy) in expected.items():
        assert len(places[name]) == len(shifts)
        for found, shift in zip(places[name], shifts):
            assert found == pytest.approx((dx + shift, dy), abs=0.02)


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_an_object_gives_the_code_of_its_name(direction):
    by_object, by_name = TikzFigure(), TikzFigure()
    a = by_object.add_node(0, 0, content="A")  # the automatic label is node0
    by_object.add_node(content="B", **{direction: a})
    by_name.add_node(0, 0, content="A", label="node0")
    by_name.add_node(content="B", **{direction: "node0"})
    assert str(by_object) == str(by_name)
    assert f"{direction.replace('_', ' ')}=node0]" in str(by_object)
    assert "(node0)" in str(by_object)
    assert Node(content="B", **{direction: a}).kwargs == {direction: "node0"}


def test_an_object_without_a_label():
    outside = Node(0, 0, content="A")
    with pytest.raises(ValueError, match="right_of needs a node with a label"):
        TikzFigure().add_node(content="B", right_of=outside)

    fig = TikzFigure()
    inside = fig.add_scope().add_node(0, 0, content="A")
    assert inside.label == ""
    new = fig.add_node(content="B", right_of=inside)
    assert (inside.label, new.label) == ("node0", "node1")
    assert new.kwargs == {"right_of": "node0"}


@pytest.mark.parametrize("direction", DIRECTIONS)
@pytest.mark.parametrize("wrong", [3, (0, 0), TikzFigure(), True])
def test_another_type_is_refused(direction, wrong):
    fig = TikzFigure()
    with pytest.raises(TypeError, match=f"{direction} needs a node, a coordinate"):
        fig.add_node(content="B", **{direction: wrong})
    assert fig.layers.get_nodes() == []


def test_a_copy_of_a_node_placed_beside_another_object():
    fig = TikzFigure()
    a, b = fig.add_node(0, 0, label="a"), fig.add_node(3, 0, label="b")
    placed = fig.add_node(right_of=a, label="c")
    assert placed.copy(right_of=b).kwargs == {"right_of": "b"}
    assert TikzFigure.from_dict(fig.to_dict()) == fig
