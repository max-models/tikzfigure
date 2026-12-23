"""Fix what a spy needs where it is written.

TikZ stores the text of a ``\\spy`` and runs it at the end of the spy scope. By then
the transformations around the spy, the coordinates of its axis and the variables of
its loop are gone. So a figure stores them with the spy.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from itertools import count

# While a figure is rendered: around the code of a spy, and in place of its number
_SPY = "\1"
_NUMBER = "\2"
_TARGET = f"(spy target {_NUMBER})"
_COPY = f"(spy copy {_NUMBER})"
_storing: ContextVar[bool] = ContextVar("storing", default=False)
_in_axis: ContextVar[bool] = ContextVar("in_axis", default=False)
#: The variables of the loops around, as names of macros, and what gives their value.
_loop_variables: ContextVar[Mapping[str, str]] = ContextVar(
    "loop_variables", default={}
)

_FRAME = r"\spyframe"
#: The defaults of the spy scope, which TikZ applies before the options of a spy. They
#: can have a transformation, so they come again after the stored one.
_DEFAULTS = "tikz@lib@spy@style"
#: A number for each pass of a loop, as the values of its variables may be anything.
_PASS = r"\spypass"
_NEXT_PASS = rf"\providecommand{_PASS}{{0}}\xdef{_PASS}{{\the\numexpr{_PASS}+1\relax}}"
_SPY_SCOPE = re.compile(r"spy\s+(?:scope|using)")


@contextmanager
def stored_spies(in_axis: bool = False) -> Iterator[None]:
    """Let the spies that are rendered here store what they need.

    Args:
        in_axis: Whether the code is that of a 3D figure, which is an axis.
    """
    storing = _storing.set(True)
    axis = _in_axis.set(in_axis)
    try:
        yield
    finally:
        _in_axis.reset(axis)
        _storing.reset(storing)


@contextmanager
def axis_body() -> Iterator[None]:
    """Let the spies that are rendered here use the coordinates of an axis."""
    token = _in_axis.set(True)
    try:
        yield
    finally:
        _in_axis.reset(token)


@contextmanager
def loop_body(variable: str, values: str) -> Iterator[None]:
    """Tell the spies that are rendered here the variables of the loop around them.

    Args:
        variable: What the loop has after its first backslash, such as ``x`` or
            ``x/\\y``.
        values: The values of the loop, as TikZ code.
    """
    outer = _loop_variables.get()
    # A value can be a macro that must stay as it is, unless it is an outer variable
    nested = any(_uses(values, name) for name in outer)
    variables = {
        name: name if nested else rf"\unexpanded\expandafter{{{name}}}"
        for name in re.findall(r"\\[A-Za-z]+", f"\\{variable}")
    }
    token = _loop_variables.set({**outer, **variables})
    try:
        yield
    finally:
        _loop_variables.reset(token)


def check_spy_scope(options: str) -> None:
    """Refuse a scope with these options in a 3D figure if it is a spy scope."""
    if _in_axis.get() and _SPY_SCOPE.search(options):
        raise ValueError(
            "A 3D figure cannot have a spy scope inside: pgfplots draws its nodes "
            "after the scope. Use spy() and configure_spy_scope() of the figure."
        )


def _uses(code: str, macro: str) -> bool:
    return re.search(rf"{re.escape(macro)}(?![A-Za-z])", code) is not None


def _is_point(position: str) -> bool:
    """Whether a position may depend on where it is read: ``(1, 0)``, not ``(a)``."""
    return re.search(r"[,:\[\\]", position) is not None


def _run_with_values(before: str, code: str, macros: Mapping[str, str]) -> str:
    """Run *code* with the values that some macros have now.

    It is one statement, so that the parser reads it as one.

    Args:
        before: Code to run first.
        code: The code, of which nothing else is expanded.
        macros: The macros, and what gives their value.
    """

    def protect(match: re.Match[str]) -> str:
        return macros.get(match[0], rf"\noexpand{match[0]}")

    code = re.sub(r"\\(?:[A-Za-z@]+|.)", protect, code.replace("#", "##"))
    return (
        f"\\pgfkeys{{/utils/exec={{\n{before}\n"
        f"\\edef\\spyhere{{{code}}}\n\\spyhere\n}}}}\n"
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
    code = _command(options, on, node, at)
    if not _storing.get():
        return f"{code}\n"

    variables = {k: v for k, v in _loop_variables.get().items() if _uses(code, k)}
    points = _is_point(on), at is not None and _is_point(at)
    if not any(points) and not variables:
        return f"{code}\n"

    if _in_axis.get():
        number = f" {_PASS}" if _loop_variables.get() else ""
        coordinates = []
        if points[0]:
            target = _TARGET.replace(")", f"{number})")
            coordinates.append(f"\\coordinate {target} at {on};\n")
            on = target
        if points[1]:
            copy = _COPY.replace(")", f"{number})")
            coordinates.append(f"\\coordinate {copy} at {at};\n")
            at = copy
        code = "".join(coordinates) + _command(options, on, node, at)
        if _loop_variables.get():
            code = _run_with_values(_NEXT_PASS, code, {**variables, _PASS: _PASS})
        else:
            code += "\n"
    else:
        # The copy needs a name for what it shows: a point is read without any
        # transformation there. The spy gives it, when all nodes are known.
        first = rf"\pgfsettransform{{{_FRAME}}}"
        if points[0]:
            first += f"\\coordinate {_TARGET} at {on};"
            on = _TARGET
        options = ", ".join(
            filter(None, [f"/utils/exec={{{first}}}", _DEFAULTS, options])
        )
        code = _run_with_values(
            rf"\pgfgettransform{{{_FRAME}}}",
            _command(options, on, node, at),
            {**variables, _FRAME: _FRAME},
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
