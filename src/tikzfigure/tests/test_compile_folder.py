"""compile_pdf() writes the PDF and leaves the other files of the folder alone."""

import shutil

import pytest

from tikzfigure import TikzFigure

pytestmark = [
    pytest.mark.latex,
    pytest.mark.skipif(
        shutil.which("pdflatex") is None, reason="pdflatex not installed"
    ),
]


def _figure(content: str = "A") -> TikzFigure:
    fig = TikzFigure()
    fig.add_node(0, 0, content=content)
    return fig


@pytest.fixture
def folder(tmp_path):
    """A folder with the files of a document of the user, called thesis."""
    for suffix in ("aux", "log", "tex", "pdf"):
        # as an .aux file that pdflatex reads, this would be an error
        (tmp_path / f"thesis.{suffix}").write_text(rf"\mine {suffix}")
    return tmp_path


def _contents(folder):
    return {path.name: path.read_bytes() for path in folder.iterdir()}


def test_only_the_pdf_is_replaced(folder):
    before = _contents(folder)
    _figure().compile_pdf(folder / "thesis.pdf")
    after = _contents(folder)
    assert after.pop("thesis.pdf").startswith(b"%PDF")
    del before["thesis.pdf"]
    assert after == before


@pytest.mark.parametrize("name", ["thesis.pdf", "new.pdf"])
def test_nothing_changes_after_an_error(folder, name):
    before = _contents(folder)
    with pytest.raises(RuntimeError, match="nosuchcommand"):
        _figure(r"\nosuchcommand").compile_pdf(folder / name)
    assert _contents(folder) == before


@pytest.mark.parametrize(
    "name, written",
    [
        ("figure.pdf", "figure.pdf"),
        ("a b.v1.pdf", "a b.v1.pdf"),
        ("a.v1", "a.v1.pdf"),
        ("sub folder/50%~#$.pdf", "sub folder/50%~#$.pdf"),
        ("A.PDF", "A.PDF"),
    ],
)
def test_relative_path(tmp_path, monkeypatch, name, written):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "sub folder").mkdir()
    _figure().compile_pdf(name)
    files = [path for path in tmp_path.rglob("*") if path.is_file()]
    assert files == [tmp_path / written]
    assert files[0].read_bytes().startswith(b"%PDF")


def test_missing_folder(tmp_path):
    with pytest.raises(FileNotFoundError, match="nowhere"):
        _figure().compile_pdf(tmp_path / "nowhere" / "a.pdf")
