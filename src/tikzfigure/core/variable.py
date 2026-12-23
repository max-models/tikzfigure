from typing import Any

from tikzfigure.core.base import TikzObject
from tikzfigure.core.serialization import (
    deserialize_tikz_value,
    plain_value,
    serialize_tikz_value,
)


class Variable(TikzObject):
    """A named pgfmath variable (``\\pgfmathsetmacro``) in a TikZ figure.

    Variables are emitted at the top of the ``tikzpicture`` environment so
    they can be referenced throughout the figure.

    Attributes:
        value: A numeric value or PGF math expression string assigned to
            this variable (e.g. ``5``, ``2.5``, or ``"sqrt(2)"``).
    """

    def __init__(
        self,
        label: str,
        value: float | str,
        layer: int | None = 0,
        comment: str | None = None,
    ) -> None:
        """Initialize a Variable.

        Args:
            label: Name of the pgfmath variable (without the leading
                backslash), e.g. ``"radius"``.
            value: Numeric value or PGF math expression string to assign
                to the variable (e.g. ``5``, ``"sqrt(2)"``, ``"sin(60)"``).
            layer: Layer index this variable belongs to. Defaults to ``0``.
            comment: Optional comment prepended in the TikZ output.
        """
        super().__init__(label=label, layer=layer, comment=comment)
        self._value = plain_value(value)

    def to_tikz(self, output_unit: str | None = None) -> str:
        """Return the TikZ representation of this variable.

        Returns:
            A TikZ comment placeholder (variable emission is handled by
            :meth:`TikzFigure.generate_tikz`).
        """
        return "% Hi\n"

    @property
    def value(self) -> int | float | str:
        """A numeric value or PGF math expression string assigned to this variable."""
        return self._value

    def to_dict(self) -> dict[str, Any]:
        """Serialize this variable to a plain dictionary.

        Returns:
            A dictionary with ``type``, ``value``, and all base-class keys.
        """
        d = super().to_dict()
        d.update({"type": "Variable", "value": self._value})
        serialized = serialize_tikz_value(d)
        if not isinstance(serialized, dict):
            raise TypeError("Serialized variable data must remain a dict.")
        return serialized

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Variable":
        """Reconstruct a Variable from a dictionary.

        Args:
            d: Dictionary as produced by :meth:`to_dict`.

        Returns:
            A new :class:`Variable` instance.
        """
        restored = deserialize_tikz_value(d)
        if not isinstance(restored, dict):
            raise TypeError("Serialized variable data must deserialize to a dict.")
        return cls(
            label=restored["label"],
            value=restored["value"],
            layer=restored.get("layer", 0),
            comment=restored.get("comment"),
        )
