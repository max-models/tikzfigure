from typing import Any

from tikzfigure.colors import ColorInput
from tikzfigure.core.object_repr import object_repr
from tikzfigure.core.serialization import deserialize_tikz_value, serialize_tikz_value


class Color:
    """Represents a TikZ color definition used with ``\\colorlet``.

    Attributes:
        color_spec: The raw TikZ color specification string.
    """

    def __init__(self, color_spec: ColorInput) -> None:
        """Initialize a Color.

        Args:
            color_spec: A TikZ color specification, such as a named color
                (``"blue"``), a mixed color (``"blue!20"``), or any other
                string accepted by ``\\colorlet`` in LaTeX.
        """
        self._color_spec = color_spec

    @property
    def color_spec(self) -> str:
        """The raw TikZ color specification string."""
        return str(self._color_spec)

    def to_tikz(self, output_unit: str | None = None) -> str:
        """Return the raw color specification."""
        return self.color_spec

    def to_dict(self) -> dict[str, Any]:
        """Serialize this color to a plain dictionary.

        Returns:
            A dictionary with ``type`` and ``color_spec`` keys.
        """
        serialized = serialize_tikz_value(
            {"type": "Color", "color_spec": self._color_spec}
        )
        if not isinstance(serialized, dict):
            raise TypeError("Serialized color data must remain a dict.")
        return serialized

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Color":
        """Reconstruct a Color from a dictionary.

        Args:
            d: Dictionary as produced by :meth:`to_dict`.

        Returns:
            A new :class:`Color` instance.
        """
        restored = deserialize_tikz_value(d)
        if not isinstance(restored, dict):
            raise TypeError("Serialized color data must deserialize to a dict.")
        return cls(color_spec=restored["color_spec"])

    def copy(self, **overrides: Any) -> "Color":
        """Return a copy of this color definition with optional overrides."""
        clone = type(self).from_dict(self.to_dict())
        if "color_spec" in overrides:
            clone._color_spec = overrides.pop("color_spec")
        if overrides:
            invalid = ", ".join(sorted(overrides))
            raise TypeError(f"Color.copy() got unexpected override(s): {invalid}")
        return clone

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Color):
            return NotImplemented
        return self.to_dict() == other.to_dict()

    def __repr__(self) -> str:
        """The class name and the arguments that are set, on one line."""
        return object_repr(self)
