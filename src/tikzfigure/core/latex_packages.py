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

#: Commands that bring in code which cannot be searched here, or that may do so.
_UNKNOWN_CODE = re.compile(
    r"\\(?:@*(?:input|include)|import|subimport|InputIfFileExists|csname|makeatletter)"
    r"(?![A-Za-z])"
    r"(?! pgf@(?:save|insert|restore)layers\\endcsname)"  # written here, for spies
)
#: The commands that load packages or libraries, and their simple form. What does
#: not have it (nested brackets, a comment in between) is not read, but unknown.
_LOAD_COMMAND = re.compile(
    r"\\(?P<command>usepackage|RequirePackage\w*|usetikzlibrary|usepgflibrary)"
    r"(?![A-Za-z])(?P<simple>\s*(?:\[[^\[\]{}%]*\]\s*)?\{(?P<names>[^{}%]*)\})?"
)
#: Packages that use neither pgfplots nor the libraries below. Another one may be
#: a style file of the user that relies on them.
_INDEPENDENT_PACKAGES = frozenset(
    "amsfonts amsmath amssymb amsthm babel bm booktabs braket cancel cmbright "
    "fontawesome5 fontenc graphicx helvet inputenc lmodern mathptmx mathrsfs "
    "mathtools mhchem microtype physics sansmath siunitx textcomp tikz upgreek "
    "xcolor xfrac".split()
)
#: TikZ libraries that draw no arrow by themselves.
_LIBRARIES_WITHOUT_ARROWS = frozenset(
    "3d arrows.meta babel backgrounds calc calendar chains decorations "
    "decorations.footprints decorations.fractals decorations.markings "
    "decorations.pathmorphing decorations.pathreplacing decorations.shapes "
    "decorations.text er fadings fit fixedpointarithmetic folding fpu intersections "
    "lindenmayersystems math matrix patterns patterns.meta perspective plothandlers "
    "plotmarks positioning quotes scopes shadings shadows shapes shapes.arrows "
    "shapes.callouts shapes.gates.logic.IEC shapes.gates.logic.US shapes.geometric "
    "shapes.misc shapes.multipart shapes.symbols snakes spy svg.path through topaths "
    "trees views".split()
)
#: TikZ libraries with arrows in their own styles, such as ``initial`` of automata.
_LIBRARIES_WITH_ARROWS = frozenset(
    "angles animations arrows automata bending circuits circuits.ee circuits.ee.IEC "
    "circuits.logic circuits.logic.CDH circuits.logic.IEC circuits.logic.US "
    "datavisualization datavisualization.formats.functions datavisualization.polar "
    "graphdrawing graphs graphs.standard mindmap petri rdf turtle".split()
)

_PGFPLOTS = re.compile(
    r"pgfplots|\\addplot|groupplot|colormap|axis\s+cs"
    r"|\\(?:begin\s*\{)?\w*(?:axis|smithchart)\b"
)

#: The tips that ``arrows.meta`` names.
_ARROW_TIPS = (
    "Barb|Hooks|Rightarrow|Implies|Latex|LaTeX|Stealth|Kite|Square|Circle|Cap|Fast"
    "|Rays|Triangle|Rectangle|Ellipse|Diamond|To|Bar|Bracket|Parenthesis"
)
_LIBRARIES = {
    # It also redraws the plain tips ``->`` and ``|-|``, which the style of a loop
    # has too, and defines the options of a tip, as in ``-{stealth[length=5mm]}``.
    # Only ``-stealth``, ``-latex`` and ``-to`` alone look the same without it.
    ArrowsMetaLibrary.name: re.compile(
        rf"[<>]|\|-|-\||-\s*\{{|arrow|\.tip|\bloop\b|\b(?:{_ARROW_TIPS})\b"
    ),
    # pgfplots loads the ones below, so they are only looked for without it.
    # A ``$`` of calc cannot be told from one of a formula.
    "calc": re.compile(r"\$|\blet\b"),
    "decorations.pathmorphing": re.compile("decorat"),
    "decorations.pathreplacing": re.compile("decorat"),
    "plotmarks": re.compile("mark"),
    "fpu": re.compile("fpu|pgfmathfloat"),
}


class LatexRequirements(NamedTuple):
    pgfplots: bool
    libraries: list[str]


def _split_names(lists: Iterable[str]) -> set[str]:
    return {name.strip() for names in lists for name in names.split(",")} - {""}


class _LoadedNames(NamedTuple):
    packages: set[str]
    libraries: set[str]
    unread: bool  # more may be loaded, by code that is not read here


def _loaded_names(
    source: str, packages: Iterable[str], libraries: Iterable[str]
) -> _LoadedNames:
    package_lists, library_lists = [*packages], [*libraries]
    unread = _UNKNOWN_CODE.search(source) is not None
    for match in _LOAD_COMMAND.finditer(source):
        if match["simple"] is None:
            unread = True
        elif "library" in match["command"]:
            library_lists.append(match["names"])
        else:
            package_lists.append(match["names"])
    return _LoadedNames(
        _split_names(package_lists), _split_names(library_lists), unread
    )


def loads_unknown_code(
    source: str, packages: Iterable[str] = (), libraries: Iterable[str] = ()
) -> bool:
    """Whether a document may use macros or styles that are not known here.

    That is so if it reads another file, or a package or library that may be the
    user's own.

    Args:
        source: The TikZ code with the document setup.
        packages: Other LaTeX packages that the document loads.
        libraries: Other TikZ libraries that the document loads.
    """
    loaded = _loaded_names(source, packages, libraries)
    return (
        loaded.unread
        or not loaded.packages <= _INDEPENDENT_PACKAGES | {"pgfplots"}
        or not loaded.libraries <= _LIBRARIES_WITHOUT_ARROWS | _LIBRARIES_WITH_ARROWS
    )


def find_requirements(
    source: str, packages: Iterable[str] = (), libraries: Iterable[str] = ()
) -> LatexRequirements:
    """What the source of a figure needs beside TikZ.

    Everything is loaded when that cannot be decided: the source reads another file,
    or a package or library is not known and may rely on pgfplots.

    Args:
        source: The TikZ code with the document setup.
        packages: Other LaTeX packages that the document loads.
        libraries: Other TikZ libraries that the document loads.

    Returns:
        Whether pgfplots is needed, and the TikZ libraries that are.
    """
    loaded = _loaded_names(source, packages, libraries)
    if (
        loads_unknown_code(source, packages, libraries)
        or "pgfplots" in loaded.packages
        or _PGFPLOTS.search(source)
    ):
        # the axes draw arrows of their own
        return LatexRequirements(True, [ArrowsMetaLibrary.name])

    needed = [name for name, used in _LIBRARIES.items() if used.search(source)]
    if (
        loaded.libraries & _LIBRARIES_WITH_ARROWS
        and ArrowsMetaLibrary.name not in needed
    ):
        needed.insert(0, ArrowsMetaLibrary.name)
    return LatexRequirements(False, needed)
