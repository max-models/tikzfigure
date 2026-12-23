"""Print the automatic label of a node only where something may refer to it.

Any text of a figure can name a node: a path, an option, a style, raw TikZ, the
document setup. So the nodes mark their automatic labels while a figure is rendered,
and the finished code is searched for each of them.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

_MARK = "\0"
_MARKED = re.compile(rf" {_MARK}\(([^{_MARK}]*)\){_MARK}")
_marking: ContextVar[bool] = ContextVar("marking", default=False)

_AUTOMATIC = re.compile(r"node\d+")
#: Code that may name nodes in a way that a search for their labels misses.
_HIDDEN_REFERENCE = re.compile(
    r"node\d*[\\#]"  # (node\i) in a loop, (node#1) in a macro
    r"|(?:[(=,]\s*|\bof\s+)node\d*\{"  # (node{\i}), but not the text of a node
    r"|node\d+\s*,\s*(?:\\[dl]?dots|\.\.\.)"  # \foreach \n in {node0,...,node9}
    r"|[{,]\s*node\s*[,}]"  # \newcommand{\n}{node} and then (\n1)
    r"|name\s+(?:prefix|suffix)"
    r"|remember\s+picture"  # another picture can use the nodes
    r"|\\(?:@*(?:input|include)|import|subimport|InputIfFileExists|csname)(?![A-Za-z])"
)


@contextmanager
def marked_labels() -> Iterator[None]:
    """Let the nodes that are rendered here mark their automatic labels."""
    token = _marking.set(True)
    try:
        yield
    finally:
        _marking.reset(token)


def node_name(label: str | None, automatic: bool) -> str:
    """The name of a node in its TikZ code, with a space before it."""
    if not label:
        return ""
    if automatic and _marking.get():
        return f" {_MARK}({label}){_MARK}"
    return f" ({label})"


def unneeded_labels(code: str, setup: str = "") -> set[str]:
    """The automatic labels in marked *code* that nothing can refer to.

    Args:
        code: Code rendered inside :func:`marked_labels`.
        setup: Other code of the same document.
    """
    source = f"{_MARKED.sub('', code)}\n{setup}"
    if _HIDDEN_REFERENCE.search(source):
        return set()
    labels = {name for name in _MARKED.findall(code) if _AUTOMATIC.fullmatch(name)}
    return labels - set(_AUTOMATIC.findall(source))


def print_needed_labels(code: str, setup: str = "") -> str:
    """Turn marked *code* into TikZ code, without the labels nothing refers to."""
    unneeded = unneeded_labels(code, setup)
    return _MARKED.sub(
        lambda match: "" if match[1] in unneeded else f" ({match[1]})", code
    )
