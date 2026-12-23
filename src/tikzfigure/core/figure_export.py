from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

#: Shown whenever local compilation fails, so users know the web API exists.
#: Web compilation is never used automatically: it uploads the figure source
#: to a third-party service, so it has to be requested explicitly.
_WEB_COMPILATION_HINT = (
    "If you do not have a local LaTeX installation, tikzfigure can compile the "
    "figure with the latex-on-http web API instead. This uploads the LaTeX "
    "source of your figure to https://latex.ytotech.com, so it is opt-in:\n"
    "    fig.savefig('figure.pdf', use_web_compilation=True)\n"
    "or set TIKZFIGURE_USE_WEB_COMPILATION=1 to enable it for the whole process."
)


def _latex_errors(output: str, max_errors: int = 3, max_lines: int = 12) -> str:
    """The first errors in the output of pdflatex.

    Each one goes from its ``!`` line to the source line it names (``l.<number>``
    and the line after it), or to the next error. The first error can be a mere
    consequence, e.g. of a missing brace, so more than one is returned.
    """
    lines = output.splitlines()
    starts = [i for i, line in enumerate(lines) if line.startswith("!")]
    errors = []
    for start, end in zip(starts, starts[1:] + [len(lines)]):
        block = lines[start : min(end, start + max_lines)]
        for index, line in enumerate(block):
            if re.match(r"l\.\d+", line):
                block = block[: index + 2]
                break
        errors.append("\n".join(block).rstrip())
    return "\n\n".join(errors[:max_errors])


class FigureExportMixin:
    def _resolve_use_web_compilation(self, use_web_compilation: bool) -> bool:
        raise NotImplementedError

    def _check(self, output_unit: str | None = None) -> Any:
        raise NotImplementedError

    def generate_standalone(
        self,
        skip_header: bool = False,
        verbose: bool = False,
        output_unit: str | None = None,
    ) -> str:
        raise NotImplementedError

    def generate_tikz(
        self,
        use_layers: bool = True,
        skip_header: bool = False,
        verbose: bool = False,
        output_unit: str | None = None,
    ) -> str:
        raise NotImplementedError

    def files(self) -> dict[str, bytes]:
        """The image files the figure's axes refer to, by file name.

        :meth:`compile_pdf` writes them where it compiles, and
        :meth:`savefig` next to a saved ``.tikz`` or ``.tex`` file.
        """
        axes = list(getattr(self, "axes", []))
        axes += [item[0] for item in getattr(self, "_subfigure_axes", [])]
        axes += [item[0] for item in getattr(self, "_subfigure_grid", {}).values()]
        files: dict[str, bytes] = {}
        for axis in axes:
            if hasattr(axis, "files"):
                files.update(axis.files())
        return files

    def _write_files(self, directory: Path) -> None:
        for name, data in self.files().items():
            (Path(directory) / name).write_bytes(data)

    def _run_optional_check(
        self, check: bool = False, output_unit: str | None = None
    ) -> None:
        if not check:
            return
        try:
            self._check(output_unit=output_unit)
        except Exception as exc:
            logger.warning("TikzFigure._check() failed: %s", exc)

    def compile_pdf(
        self,
        filename: Path | str = Path("output.pdf"),
        verbose: bool = False,
        use_web_compilation: bool = False,
        output_unit: str | None = None,
        check: bool = False,
    ) -> None:
        """Compile the figure to a PDF.

        Only *filename* is written, and only when the figure compiled.

        Args:
            filename: The PDF to write; ``.pdf`` is added when it is missing.
            verbose: If ``True``, print the LaTeX document and the command.
            use_web_compilation: Upload the document to a web service instead
                of running a local pdflatex.
            output_unit: Unit to convert the lengths to.
            check: If ``True``, check first that the figure survives saving
                and loading, and log a warning when it does not.

        Raises:
            FileNotFoundError: If the folder of *filename* does not exist.
            RuntimeError: If pdflatex is missing or reports an error.
        """
        if isinstance(filename, str):
            filename = Path(filename)

        use_web_compilation = self._resolve_use_web_compilation(use_web_compilation)
        self._run_optional_check(check=check, output_unit=output_unit)
        latex_document = self.generate_standalone(output_unit=output_unit)
        if verbose:
            print(latex_document)

        if use_web_compilation:
            from tikzfigure.core.web_compiler import compile_with_latex_on_http

            if self.files():
                raise RuntimeError(
                    "web compilation cannot include the figure's image files; "
                    "compile it locally instead"
                )

            compile_with_latex_on_http(latex_document, filename, verbose=verbose)
            return

        if filename.suffix.lower() != ".pdf":
            filename = filename.with_name(f"{filename.name}.pdf")
        if not filename.parent.is_dir():
            raise FileNotFoundError(
                f"The folder {str(filename.parent)!r} for {filename.name!r} does "
                "not exist."
            )
        # pdflatex only sees a temporary directory, so that it neither reads nor
        # replaces files of the user, such as the .aux file of a document there
        with tempfile.TemporaryDirectory() as tempdir:
            tex_file = Path(tempdir) / "figure.tex"
            with open(tex_file, "w") as f:
                f.write(latex_document)
            self._write_files(Path(tempdir))
            cmd = ["pdflatex", "-interaction=nonstopmode", tex_file.name]
            if verbose:
                print(f"{cmd =}")
            try:
                subprocess.run(
                    cmd,
                    cwd=tempdir,
                    check=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    # TeX wraps its messages at 79 characters, also inside names
                    env={**os.environ, "max_print_line": "1000"},
                )
            except FileNotFoundError as e:
                raise RuntimeError(
                    f"pdflatex was not found on this system ({e}).\n\n"
                    f"{_WEB_COMPILATION_HINT}"
                ) from e
            except subprocess.CalledProcessError as e:
                details = e.stderr.decode() if e.stderr else str(e)
                # pdflatex reports errors on stdout
                output = e.stdout.decode(errors="replace") if e.stdout else ""
                if errors := _latex_errors(output):
                    details += f"\n\n{errors}"
                raise RuntimeError(
                    "pdflatex failed to compile the figure:\n\n"
                    f"{details}\n\n"
                    f"{_WEB_COMPILATION_HINT}"
                ) from e
            shutil.copyfile(tex_file.with_suffix(".pdf"), filename)

    def savefig(
        self,
        filename: Path | str,
        dpi: int = 300,
        verbose: bool = False,
        transparent: bool = True,
        use_web_compilation: bool = False,
        output_unit: str | None = None,
        check: bool = False,
    ) -> None:
        if isinstance(filename, str):
            filename = Path(filename)

        use_web_compilation = self._resolve_use_web_compilation(use_web_compilation)
        self._run_optional_check(check=check, output_unit=output_unit)
        ext = filename.suffix.lower()

        if ext == ".pdf":
            compile_pdf_kwargs: dict[str, Any] = {
                "filename": filename,
                "verbose": verbose,
                "use_web_compilation": use_web_compilation,
            }
            if output_unit is not None:
                compile_pdf_kwargs["output_unit"] = output_unit
            self.compile_pdf(**compile_pdf_kwargs)
        elif ext == ".tikz":
            if verbose:
                print(f"Saving TikZ code to {filename}")
            tikz_code = self.generate_tikz(output_unit=output_unit)
            with open(filename, "w") as f:
                f.write(tikz_code)
            self._write_files(filename.parent)
        elif ext == ".tex":
            if verbose:
                print(f"Saving standalone LaTeX document to {filename}")
            with open(filename, "w") as f:
                f.write(self.generate_standalone(output_unit=output_unit))
            self._write_files(filename.parent)
        elif ext in [".png", ".jpg", ".jpeg"]:
            try:
                import pymupdf
            except ImportError as e:
                raise ImportError(
                    f"PyMuPDF is required to save {ext} files. "
                    'Install it with: uv add "tikzfigure[vis]"'
                ) from e

            with tempfile.TemporaryDirectory() as tempdir:
                temp_pdf = Path(tempdir) / "temp.pdf"

                if verbose:
                    print(f"Compiling TikZ to temporary PDF: {temp_pdf}")

                raster_compile_pdf_kwargs: dict[str, Any] = {
                    "filename": temp_pdf,
                    "verbose": verbose,
                    "use_web_compilation": use_web_compilation,
                }
                if output_unit is not None:
                    raster_compile_pdf_kwargs["output_unit"] = output_unit
                self.compile_pdf(**raster_compile_pdf_kwargs)

                if verbose:
                    print(f"Converting {temp_pdf} → {filename}")

                doc = pymupdf.open(temp_pdf)
                page = doc[0]
                use_alpha = transparent and ext == ".png"
                pix = page.get_pixmap(dpi=dpi, alpha=use_alpha)
                pix.save(filename)
                doc.close()
        else:
            raise ValueError(f"Unsupported file format: {ext}")

    def _show_matplotlib(
        self,
        dpi: int = 300,
        verbose: bool = False,
        transparent: bool = True,
        use_web_compilation: bool = False,
        output_unit: str | None = None,
    ) -> None:
        try:
            import matplotlib.image as mpimg
            import matplotlib.pyplot as plt
        except ImportError:
            raise ImportError(
                "matplotlib is required for this backend. "
                "Install with: pip install matplotlib\n"
                "Or use backend='system' or backend='pillow'"
            )

        if verbose:
            print("Using matplotlib backend for display.")

        with tempfile.TemporaryDirectory() as tempdir:
            temp_png = Path(tempdir) / "temp.png"
            savefig_kwargs: dict[str, Any] = {
                "filename": temp_png,
                "dpi": dpi,
                "verbose": verbose,
                "use_web_compilation": use_web_compilation,
            }
            if output_unit is not None:
                savefig_kwargs["output_unit"] = output_unit
            self.savefig(**savefig_kwargs)

            img = mpimg.imread(temp_png)
            height_width_ratio = img.shape[0] / img.shape[1]

            fig, ax = plt.subplots(figsize=(10, 10 * height_width_ratio))
            ax.imshow(img)
            ax.axis("off")
            plt.tight_layout(pad=0)
            plt.show()

    def _show_system(
        self,
        dpi: int = 300,
        transparent: bool = True,
        verbose: bool = False,
        use_web_compilation: bool = False,
        output_unit: str | None = None,
    ) -> None:
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            temp_path = tmp.name

        savefig_kwargs: dict[str, Any] = {
            "filename": temp_path,
            "dpi": dpi,
            "transparent": transparent,
            "verbose": verbose,
            "use_web_compilation": use_web_compilation,
        }
        if output_unit is not None:
            savefig_kwargs["output_unit"] = output_unit
        try:
            self.savefig(**savefig_kwargs)
        except Exception:
            Path(temp_path).unlink(missing_ok=True)
            raise

        try:
            import platform

            system = platform.system()

            if system == "Darwin":
                subprocess.run(["open", temp_path], check=True)
            elif system == "Linux":
                subprocess.run(["xdg-open", temp_path], check=True)
            elif system == "Windows":
                os.startfile(temp_path)  # type: ignore[attr-defined]
            else:
                print(f"Saved figure to: {temp_path}")
                print("Please open manually (unsupported platform for auto-display)")
        except Exception as e:
            print(f"Could not open figure automatically: {e}")
            print(f"Figure saved to: {temp_path}")

    def _show_pillow(
        self,
        dpi: int = 300,
        verbose: bool = False,
        transparent: bool = True,
        use_web_compilation: bool = False,
        output_unit: str | None = None,
    ) -> None:
        try:
            from PIL import Image
        except ImportError:
            raise ImportError(
                "Pillow is required for this backend. "
                "Install with: pip install Pillow\n"
                "Or use backend='system' or backend='matplotlib'"
            )

        with tempfile.TemporaryDirectory() as tempdir:
            temp_png = Path(tempdir) / "temp.png"
            savefig_kwargs: dict[str, Any] = {
                "filename": temp_png,
                "dpi": dpi,
                "transparent": transparent,
                "verbose": verbose,
                "use_web_compilation": use_web_compilation,
            }
            if output_unit is not None:
                savefig_kwargs["output_unit"] = output_unit
            self.savefig(**savefig_kwargs)

            img = Image.open(temp_png)
            img.show()

    def show(
        self,
        width: int | None = None,
        height: int | None = None,
        dpi: int = 300,
        verbose: bool = False,
        backend: str = "matplotlib",
        transparent: bool = True,
        use_web_compilation: bool = False,
        output_unit: str | None = None,
        check: bool = False,
    ) -> None:
        use_web_compilation = self._resolve_use_web_compilation(use_web_compilation)
        self._run_optional_check(check=check, output_unit=output_unit)

        if os.environ.get("tikzfigure_NO_SHOW") == "1" or os.environ.get(
            "PYTEST_CURRENT_TEST"
        ):
            if verbose:
                print("Display suppressed (test/headless mode).")
            return

        try:
            from IPython import get_ipython

            if get_ipython() is not None and "IPKernelApp" in get_ipython().config:
                from IPython.display import Image, display

                with tempfile.TemporaryDirectory() as tempdir:
                    temp_pdf = Path(tempdir) / "temp.png"
                    savefig_kwargs: dict[str, Any] = {
                        "filename": temp_pdf,
                        "transparent": transparent,
                        "verbose": verbose,
                        "use_web_compilation": use_web_compilation,
                    }
                    if output_unit is not None:
                        savefig_kwargs["output_unit"] = output_unit
                    self.savefig(**savefig_kwargs)
                    display(Image(filename=temp_pdf, width=width, height=height))
                return
        except (ImportError, AttributeError):
            pass

        if backend == "matplotlib":
            self._show_matplotlib(
                dpi=dpi,
                verbose=verbose,
                transparent=transparent,
                use_web_compilation=use_web_compilation,
                output_unit=output_unit,
            )
        elif backend == "system":
            self._show_system(
                dpi=dpi,
                verbose=verbose,
                transparent=transparent,
                use_web_compilation=use_web_compilation,
                output_unit=output_unit,
            )
        elif backend == "pillow":
            self._show_pillow(
                dpi=dpi,
                verbose=verbose,
                transparent=transparent,
                use_web_compilation=use_web_compilation,
                output_unit=output_unit,
            )
        else:
            raise ValueError(
                f"Unknown backend '{backend}'. "
                "Options: 'matplotlib', 'system', 'pillow'"
            )
