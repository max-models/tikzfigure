"""Print the automatic label of a node only where something may refer to it.

Any text of a figure can name a node: a path, an option, a style, raw TikZ, the
document setup. So the nodes mark their automatic labels while a figure is rendered,
and the finished code is searched for each of them.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from typing import NamedTuple

from tikzfigure.core.latex_packages import loads_unknown_code

_MARK = "\0"
_MARKED = re.compile(rf" {_MARK}\(([^{_MARK}]*)\){_MARK}")
_marking: ContextVar[bool] = ContextVar("marking", default=False)

_AUTOMATIC = re.compile(r"node\d+")
_COMMENT = re.compile(r"(?<!\\)%.*\n[ \t]*")
#: Code that may name nodes in a way that a search for their labels misses.
_HIDDEN_REFERENCE = re.compile(
    r"node\d*[\\#]"  # (node\i) in a loop, (node#1) in a macro
    r"|(?:[(=,]\s*|\bof\s+)node\d*\{"  # (node{\i}), but not the text of a node
    # A value that a macro or a loop can put together with others, or that is part of
    # a range: \foreach \a/\b in {node/0,node/1}, \foreach \n in {node0,...,node9}
    r"|[({,/]\s*node\d*\s*[,}/]"
    r"|name\s+(?:prefix|suffix)"
    r"|remember\s+picture"  # another picture can use the nodes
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


class Document(NamedTuple):
    """What a document has besides the code of a figure."""

    setup: str = ""
    packages: Sequence[str] = ()
    libraries: Sequence[str] = ()


def unneeded_labels(code: str, document: Document) -> set[str]:
    """The automatic labels in marked *code* that nothing can refer to.

    Args:
        code: Code rendered inside :func:`marked_labels`.
        document: The rest of the document, which can refer to them too.
    """
    source = f"{_MARKED.sub('', code)}\n{document.setup}"
    source += "\n" + _COMMENT.sub("", source)  # a comment can split a name
    if _HIDDEN_REFERENCE.search(source) or loads_unknown_code(
        source, document.packages, document.libraries
    ):
        return set()
    labels = {name for name in _MARKED.findall(code) if _AUTOMATIC.fullmatch(name)}
    return labels - set(_AUTOMATIC.findall(source))


def print_needed_labels(code: str, document: Document) -> str:
    """Turn marked *code* into TikZ code, without the labels nothing refers to.

    The code of a subfigure stays marked, for the figure around it to decide.
    """
    if _marking.get():
        return code
    unneeded = unneeded_labels(code, document)
    return _MARKED.sub(
        lambda match: "" if match[1] in unneeded else f" ({match[1]})", code
    )
