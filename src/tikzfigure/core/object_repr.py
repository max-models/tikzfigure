"""The one-line ``repr`` of the TikZ objects."""

from __future__ import annotations

import inspect
import reprlib
from typing import Any

#: Arguments that connect an object to its figure, not something the user set.
_INTERNAL = frozenset(
    {
        "enter_callback",
        "exit_callback",
        "library_loader",
        "node_resolver",
        "spy_scope_enabler",
    }
)
_MISSING = object()


class _ShortRepr(reprlib.Repr):
    """Shortens long values, and names a labelled object by its label only."""

    def __init__(self) -> None:
        super().__init__()
        self.fillvalue = "..."  # not set before Python 3.11
        self.maxstring = 40
        self.maxother = 60
        self.maxlist = self.maxtuple = self.maxdict = 4

    def repr_instance(self, x: Any, level: int) -> str:
        from tikzfigure.core.base import TikzObject

        if isinstance(x, TikzObject) and x.label:
            return f"<{type(x).__name__} {self.repr1(x.label, level)}>"
        # an array has a repr of several lines
        text = " ".join(repr(x).split())
        if len(text) > self.maxother and not isinstance(x, TikzObject):
            half = (self.maxother - len(self.fillvalue)) // 2
            text = text[:half] + self.fillvalue + text[-half:]
        return text


_short = _ShortRepr()


def _is_default(value: Any, default: Any) -> bool:
    if value is default:
        return True
    if default is None or default == ():  # may be stored as another empty value
        return isinstance(value, (str, list, tuple, dict)) and not value
    return type(value) is type(default) and bool(value == default)


def object_repr(obj: Any) -> str:
    """The class name and the constructor arguments of *obj* that are set.

    Arguments with their default value are left out, long ones are shortened.
    """
    parameters = inspect.signature(type(obj).__init__).parameters
    options = dict(getattr(obj, "_kwargs", {}))
    values: dict[str, Any] = {}
    for name, parameter in list(parameters.items())[1:]:
        if name in _INTERNAL or parameter.kind is parameter.VAR_KEYWORD:
            continue
        # an argument can be stored with the options that are passed on
        value = getattr(obj, f"_{name}", options.pop(name, _MISSING))
        if value is _MISSING and not callable(getattr(type(obj), name, None)):
            value = getattr(obj, name, _MISSING)
        if value is not _MISSING and not _is_default(value, parameter.default):
            values[name] = value
    values.update({k: v for k, v in options.items() if v is not None})
    arguments = ", ".join(f"{name}={_short.repr(v)}" for name, v in values.items())
    return f"{type(obj).__name__}({arguments})"
