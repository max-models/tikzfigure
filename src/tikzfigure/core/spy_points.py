"""Fix what a spy looks at where it is written.

TikZ stores the text of a ``\\spy`` and runs it at the end of the spy scope. By then
the transformations around the spy, the coordinates of its axis and the variables of
its loop are gone. So a figure names the points of a spy with coordinates, and a spy
in a loop gets the values of the variables before it is stored.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from itertools import count

# While a figure is rendered: around the code of a spy, and in place of its number
_SPY = "\1"
_NUMBER = "\2"
_naming: ContextVar[bool] = ContextVar("naming", default=False)
_loop_variables: ContextVar[tuple[str, ...]] = ContextVar("loop_variables", default=())

#: A number for each pass of a loop, as the values of its variables may be anything.
_PASS = r"\spypass"
_NEXT_PASS = (
    rf"\providecommand{_PASS}{{0}}\xdef{_PASS}{{\the\numexpr{_PASS}+1\relax}}" + "\n"
)


@contextmanager
def named_spy_points() -> Iterator[None]:
    """Let the spies that are rendered here name their points."""
    token = _naming.set(True)
    try:
        yield
    finally:
        _naming.reset(token)


@contextmanager
def loop_body(variable: str) -> Iterator[None]:
    """Tell the spies that are rendered here the variables of the loop around them.

    Args:
        variable: What the loop has after its first backslash, such as ``x`` or
            ``x/\\y``.
    """
    names = re.findall(r"\\([A-Za-z]+)", f"\\{variable}")
    token = _loop_variables.set((*_loop_variables.get(), *names))
    try:
        yield
    finally:
        _loop_variables.reset(token)


def _is_point(position: str) -> bool:
    """Whether a position depends on where it is read: ``(1, 0)``, but not ``(a.north)``."""
    return re.search(r"[,:\[]", position) is not None


def _with_loop_values(code: str, variables: tuple[str, ...]) -> str:
    """Run *code* with the variables replaced by their values, and nothing else."""
    kept = {rf"\{name}" for name in variables} | {_PASS}

    def protect(match: re.Match[str]) -> str:
        return match[0] if match[0] in kept else rf"\noexpand{match[0]}"

    code = re.sub(r"\\(?:[A-Za-z@]+|.)|~", protect, code)
    return f"\\edef\\spyhere{{%\n{code}}}\\spyhere\n"


def spy_code(before: str, on: str, between: str, at: str | None) -> str:
    """The code of a spy.

    Args:
        before: What comes before the position it looks at.
        on: The position it looks at.
        between: What comes between the two positions.
        at: The position of the copy, if it has one.
    """

    def command(on: str, at: str | None) -> str:
        return f"{before}{on}{between}{'' if at is None else f' at {at}'};\n"

    if not _naming.get():
        return command(on, at)

    variables = _loop_variables.get()
    number = f"{_NUMBER} {_PASS}" if variables else _NUMBER
    coordinates = ""

    def named(position: str, purpose: str) -> str:
        nonlocal coordinates
        if not _is_point(position):
            return position
        name = f"(spy {purpose} {number})"
        coordinates += f"\\coordinate {name} at {position};\n"
        return name

    on = named(on, "target")
    at = None if at is None else named(at, "copy")
    code = coordinates + command(on, at)
    if variables:
        code = _with_loop_values(code, variables)
        if coordinates:
            code = _NEXT_PASS + code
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
