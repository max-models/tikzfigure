"""Keep what a spy needs from the place where it is written.

TikZ stores the text of a ``\\spy`` and runs it at the end of the spy scope. By then
the transformations around the spy, the coordinates of its axis and the variables of
its loop are gone. So a figure stores them with the spy.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from itertools import count

# While a figure is rendered: around the code of a spy, and in place of its number
_SPY = "\1"
_NUMBER = "\2"
_storing: ContextVar[bool] = ContextVar("storing", default=False)
_in_axis: ContextVar[bool] = ContextVar("in_axis", default=False)
_in_loop: ContextVar[bool] = ContextVar("in_loop", default=False)
#: The macros of the figure and of the loops around, from the outermost to the innermost.
_variables: ContextVar[tuple[str, ...]] = ContextVar("variables", default=())

# The transformation and the unit vectors: what stores them, and what sets them again.
_VECTORS = {"x": "{1}{0}{0}", "y": "{0}{1}{0}", "z": "{0}{0}{1}"}
_STORE_FRAME = r"\pgfgettransform{\spyframe}" + "".join(
    rf"\pgfpointxyz{unit}\pgfgetlastxy{{\spy{name}x}}{{\spy{name}y}}"
    for name, unit in _VECTORS.items()
)
_SET_FRAME = r"\noexpand\pgfsettransform{\spyframe}" + "".join(
    rf"\noexpand\pgfset{name}vec{{\noexpand\pgfpoint{{\spy{name}x}}{{\spy{name}y}}}}"
    for name in _VECTORS
)
#: The defaults of the spy scope, which TikZ applies before the options of a spy. They
#: can have a transformation, so they come again after the stored one.
_DEFAULTS = "tikz@lib@spy@style"
#: A number for each pass of a loop, as the values of its variables may be anything.
_PASS = r"\spypass"
_NEXT_PASS = rf"\providecommand{_PASS}{{0}}\xdef{_PASS}{{\the\numexpr{_PASS}+1\relax}}"
_SPY_SCOPE = re.compile(r"spy\s+(?:scope|using)")


@contextmanager
def _set(variable: ContextVar, value: object) -> Iterator[None]:
    token = variable.set(value)
    try:
        yield
    finally:
        variable.reset(token)


@contextmanager
def stored_spies(
    in_axis: bool = False, variables: Iterable[str] = ()
) -> Iterator[None]:
    """Let the spies that are rendered here store what they need.

    Args:
        in_axis: Whether the code is that of a 3D figure, which is an axis.
        variables: The names of the variables of the figure.
    """
    macros = tuple(f"\\{name}" for name in variables)
    with _set(_storing, True), _set(_in_axis, in_axis), _set(_variables, macros):
        yield


@contextmanager
def axis_body() -> Iterator[None]:
    """Let the spies that are rendered here use the coordinates of an axis."""
    with _set(_in_axis, True):
        yield


@contextmanager
def loop_body(variable: str) -> Iterator[None]:
    """Tell the spies that are rendered here the variables of the loop around them.

    Args:
        variable: What the loop has after its first backslash, such as ``x`` or
            ``x/\\y``.
    """
    macros = re.findall(r"\\[A-Za-z]+", f"\\{variable}")
    with _set(_in_loop, True), _set(_variables, (*_variables.get(), *macros)):
        yield


def check_spy_scope(options: str) -> None:
    """Refuse a scope with these options in a 3D figure if it is a spy scope."""
    if _in_axis.get() and _SPY_SCOPE.search(options):
        raise ValueError(
            "A 3D figure cannot have a spy scope inside: pgfplots draws its nodes "
            "after the scope. Use spy() and configure_spy_scope() of the figure."
        )


def _is_point(position: str) -> bool:
    """Whether a position may depend on where it is read: ``(1, 0)``, not ``(a)``."""
    return re.search(r"[,:\[\\]", position) is not None


def _protect(code: str) -> str:
    """Keep an ``\\edef`` from expanding *code*."""
    return re.sub(r"(\\(?:[A-Za-z@]+|.))", r"\\noexpand\1", code)


def _stored_variables(code: str) -> str:
    """Definitions, inside an ``\\edef``, of the variables that *code* may use.

    The value of one can use another, as in a loop over ``\\small/\\x``.
    """
    variables = dict.fromkeys(_variables.get())
    if not set(re.findall(r"\\[A-Za-z]+", code)) & set(variables):
        return ""
    return "".join(
        rf"\noexpand\def\noexpand{name}{{\unexpanded\expandafter{{{name}}}}}"
        for name in variables
    )


def _command(options: str, on: str, node: str, at: str | None) -> str:
    option_block = f"[{options}]" if options else ""
    place = "" if at is None else f" at {at}"
    return f"\\spy{option_block} on {on} in node{node}{place};"


def spy_code(options: str, on: str, node: str, at: str | None) -> str:
    """The code of a spy.

    Args:
        options: Its options.
        on: The position it looks at.
        node: The name and the options of the node with the copy, with a space before.
        at: The position of that node, if it has one.
    """
    plain = _command(options, on, node, at) + "\n"
    if not _storing.get():
        return plain

    in_axis, in_loop = _in_axis.get(), _in_loop.get()
    late = _stored_variables(options + node)
    points = _is_point(on), at is not None and _is_point(at)
    if not any(points) and not late:
        return plain

    # Positions are expanded where they are written, the rest is run later as it is
    before, coordinates = "", ""
    number = f"{_NUMBER} {_PASS}" if in_axis and in_loop else _NUMBER
    target, copy = f"(spy target {number})", f"(spy copy {number})"
    if in_axis:  # only the axis can read its coordinates
        before = _NEXT_PASS if in_loop else ""
        if points[0]:
            coordinates += f"\\coordinate {target} at {on};\n"
            on = target
        if points[1]:
            coordinates += f"\\coordinate {copy} at {at};\n"
            at = copy
        if not in_loop and not late:
            code = coordinates + _command(options, on, node, at) + "\n"
            return f"{_SPY}{code}{_SPY}"
        coordinates = coordinates.replace("\\coordinate", "\\noexpand\\coordinate")
    else:
        # The copy needs a name for what it shows: a point is read without any
        # transformation there. The spy gives it, when all nodes are known.
        before = _STORE_FRAME
        late = _SET_FRAME + late
        if points[0]:
            late += f"\\noexpand\\coordinate {target} at {on};"
            on = target

    stored = [f"/utils/exec={{{late}}}", "" if in_axis else _DEFAULTS]
    all_options = ", ".join(filter(None, [*stored, _protect(options)]))
    command = _command(all_options, on, _protect(node), at)
    # One statement, so that the parser reads it as one
    code = (
        f"\\pgfkeys{{/utils/exec={{\n{before}\n"
        f"\\edef\\spyhere{{{coordinates}\\noexpand{command}}}\n\\spyhere\n}}}}\n"
    )
    return f"{_SPY}{code}{_SPY}"


def number_spies(code: str, document_setup: str = "") -> str:
    """Give each spy in the code of a figure a number that no name in it has."""
    taken = set(re.findall(r"spy (?:target|copy) (\d+)", f"{code}\n{document_setup}"))
    numbers = (str(n) for n in count(1) if str(n) not in taken)

    def numbered(match: re.Match[str]) -> str:
        if _NUMBER not in match[1]:
            return match[1]
        return match[1].replace(_NUMBER, next(numbers))

    return re.sub(rf"{_SPY}([^{_SPY}]*){_SPY}", numbered, code)
