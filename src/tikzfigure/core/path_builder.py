from __future__ import annotations

from collections.abc import Iterable, Mapping
from copy import deepcopy
from typing import Any

from tikzfigure.core.coordinate import Coordinate
from tikzfigure.core.node import Node
from tikzfigure.core.types import _Option
from tikzfigure.options import OptionInput, normalize_options
from tikzfigure.units import TikzDimension

SegmentOption = dict[str, Any] | _Option | None
PathPoint = Node | Coordinate


class NodePathBuilder:
    """Internal fluent builder for chained path segments."""

    def __init__(self, start: PathPoint) -> None:
        self._nodes: list[PathPoint] = [start]
        self._segment_options: list[SegmentOption] = []

    @staticmethod
    def _normalize_segment_options(
        options: OptionInput | None = None,
        **kwargs: Any,
    ) -> SegmentOption:
        flag_options = normalize_options(options)

        if not flag_options and not kwargs:
            return None

        segment: dict[str, Any] = {}
        if flag_options:
            segment["options"] = flag_options
        segment.update(kwargs)
        return segment

    def to(
        self,
        target: PathPoint,
        options: OptionInput | None = None,
        **kwargs: Any,
    ) -> NodePathBuilder:
        if not isinstance(target, (Node, Coordinate)):
            raise TypeError(
                "NodePathBuilder.to() only supports Node or Coordinate targets."
            )

        self._nodes.append(target)
        self._segment_options.append(
            self._normalize_segment_options(options=options, **kwargs)
        )
        return self

    def arc(
        self,
        start_angle: float,
        end_angle: float,
        radius: float | str | TikzDimension,
        options: OptionInput | None = None,
        **kwargs: Any,
    ) -> NodePathBuilder:
        self._segment_options.append(
            self._normalize_segment_options(
                options=options,
                connector="arc",
                start_angle=start_angle,
                end_angle=end_angle,
                radius=radius,
                **kwargs,
            )
        )
        return self

    def node(
        self,
        content: Any = "",
        at: Any = None,
        foreach: Mapping[str, Iterable[Any]] | None = None,
        options: OptionInput | None = None,
        **kwargs: Any,
    ) -> NodePathBuilder:
        """Put a node on the path, after the last point.

        ``.node(r"\\x", at=(r"\\x", 0), foreach={"x": [1, 2, 3]})`` gives
        ``node foreach \\x in {1,2,3} at (\\x, 0) {\\x}``.

        Args:
            content: Text or LaTeX content of the node.
            at: Its position: coordinates, a node, or a string such as
                ``"a.north"``. By default it is at the last point.
            foreach: The variables of a loop that repeats the node, with their
                values. Several variables give nested loops.
            options: Flag-style TikZ options of the node.
            **kwargs: Keyword-style TikZ options of the node.
        """
        segment = {"connector": "node", "content": content, **kwargs}
        if at is not None:
            segment["at"] = at
        if foreach is not None:
            segment["foreach"] = foreach
        self._segment_options.append(
            self._normalize_segment_options(options=options, **segment)
        )
        return self

    @property
    def nodes(self) -> list[PathPoint]:
        return list(self._nodes)

    @property
    def segment_options(self) -> list[SegmentOption] | None:
        if not self._segment_options:
            return None
        return deepcopy(self._segment_options)
