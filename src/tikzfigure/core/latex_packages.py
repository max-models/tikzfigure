"""Which LaTeX packages and TikZ libraries the source of a figure needs.

The source is searched as text, so raw TikZ, options given as strings, styles and
the document setup count like everything else. A match that is none only loads a
package too many, while a missing package breaks the figure: the patterns are wide.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import NamedTuple

from tikzfigure.core.tikz_library import ArrowsMetaLibrary

#: Commands that bring in code which cannot be searched here.
_UNKNOWN_CODE = re.compile(
    r"\\(?:input|include|import|subimport|InputIfFileExists|csname)\b"
)
_USEPACKAGE = re.compile(
    r"\\(?:usepackage|RequirePackage)\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}"
)
#: Packages that use neither pgfplots nor the libraries below. Another one may be
#: a style file of the user that relies on them.
_INDEPENDENT_PACKAGES = frozenset(
    "amsfonts amsmath amssymb amsthm babel bm booktabs braket cancel cmbright "
    "fontawesome5 fontenc graphicx helvet inputenc lmodern mathptmx mathrsfs "
    "mathtools mhchem microtype physics sansmath siunitx textcomp tikz upgreek "
    "xcolor xfrac".split()
)

_PGFPLOTS = re.compile(
    r"pgfplots|\\addplot|\\nextgroupplot|groupplot|colormap|axis\s+cs"
    r"|\\(?:begin\s*\{)?\w*(?:axis|smithchart)\b"
)

#: The tips that ``arrows.meta`` names.
_ARROW_TIPS = (
    "Barb|Hooks|Rightarrow|Implies|Latex|LaTeX|Stealth|Kite|Square|Circle|Cap|Fast"
    "|Rays|Triangle|Rectangle|Ellipse|Diamond|To|Bar|Bracket|Parenthesis"
)
_LIBRARIES = {
    # It also redraws the plain tips ``->`` and ``|-|``, and defines the options of a
    # tip, as in ``-{stealth[length=5mm]}``: any arrow counts.
    ArrowsMetaLibrary.name: re.compile(
        rf"[<>]|\|-|-\||-\s*\{{|arrow|\.tip|\b(?:{_ARROW_TIPS})\b"
    ),
    # pgfplots loads the ones below, so they are only looked for without it
    "calc": re.compile(r"\(\s*(?:\[[^\]]*\]\s*)?\$|\blet\b"),
    "decorations.pathmorphing": re.compile("decorat"),
    "decorations.pathreplacing": re.compile("decorat"),
    "plotmarks": re.compile("mark"),
    "fpu": re.compile("fpu"),
}


class LatexRequirements(NamedTuple):
    pgfplots: bool
    libraries: list[str]


def _unknown_package(source: str, packages: Iterable[str]) -> bool:
    lists = [*packages, *_USEPACKAGE.findall(source)]
    names = {name.strip() for names in lists for name in names.split(",")}
    return not names <= _INDEPENDENT_PACKAGES


def find_requirements(source: str, packages: Iterable[str] = ()) -> LatexRequirements:
    """What *source*, the TikZ code with the document setup, needs beside TikZ.

    Everything is loaded when the source cannot be judged: it reads another file,
    or uses one of *packages* or of its own packages that may rely on pgfplots.
    """
    if (
        _PGFPLOTS.search(source)
        or _UNKNOWN_CODE.search(source)
        or _unknown_package(source, packages)
    ):
        # the axes draw arrows of their own
        return LatexRequirements(True, [ArrowsMetaLibrary.name])
    return LatexRequirements(
        False, [name for name, used in _LIBRARIES.items() if used.search(source)]
    )
