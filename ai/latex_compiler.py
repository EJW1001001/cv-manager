"""Compile LaTeX to PDF with the Tectonic engine.

Tectonic is a single self-contained binary that downloads the LaTeX packages it needs
on first use, so no TeX Live installation is required. It is looked up on ``PATH`` first,
then at ``bin/tectonic`` (or ``bin/tectonic.exe``) inside the repo; ``bin/`` is
git-ignored, see the README for installation. Tests mock :func:`compile_latex`.
"""

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from pypdf import PdfReader

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BUNDLED_TECTONIC = PROJECT_ROOT / "bin" / "tectonic"
WINDOWS_BUNDLED_TECTONIC = PROJECT_ROOT / "bin" / "tectonic.exe"
COMPILE_TIMEOUT = 90


class LatexCompileError(Exception):
    """Compilation failed; the message holds the last lines of the compiler log."""


# The source is user-edited text and also LLM output steered by a job posting, so it is untrusted:
# a line such as ``\input{/etc/passwd}`` would print a server file into the user's PDF.
_FILE_COMMAND = re.compile(
    r"\\(?:input|include|InputIfFileExists|includegraphics|openin|verbatiminput|lstinputlisting|"
    r"includepdf|bibliography|addbibresource)(?![a-zA-Z])\s*(?:\d+\s*=?\s*)?(?:\[[^\]]*\]\s*)*\{?\s*([^}\s]*)"
)
_SHELL_OR_WRITE = re.compile(r"\\(?:write18|openout|ShellEscape|directlua)(?![a-zA-Z])|\\immediate\s*\\write(?![a-zA-Z])")


def check_source_is_safe(source: str) -> None:
    """Reject LaTeX that writes files, runs commands or reads outside the working folder.

    Raises:
        LatexCompileError: The source uses one of those features.
    """
    if _SHELL_OR_WRITE.search(source):
        raise LatexCompileError("The LaTeX source uses a file-writing or shell command, which is not allowed.")
    for match in _FILE_COMMAND.finditer(source):
        target = match.group(1)
        if target.startswith(("/", "\\", "~")) or ".." in target or ":" in target:
            raise LatexCompileError(f"The LaTeX source reads a file outside its folder ({target!r}), which is not allowed.")


def _tectonic_path() -> str:
    """Locate the Tectonic binary.

    Raises:
        LatexCompileError: Tectonic is not installed.
    """
    system_path = shutil.which("tectonic")
    if system_path:
        return system_path
    for bundled_path in (BUNDLED_TECTONIC, WINDOWS_BUNDLED_TECTONIC):
        if bundled_path.exists():
            return str(bundled_path)
    raise LatexCompileError(
        "Tectonic (LaTeX engine) was not found on PATH or at bin/tectonic."
    )


def compile_latex(source: str, output_pdf_path: str) -> str:
    """Compile ``source`` in a temporary directory and copy the PDF to ``output_pdf_path``.

    Returns:
        ``output_pdf_path``.

    Raises:
        LatexCompileError: Tectonic missing, compilation error or timeout. The message is
            the log tail, which is what the LLM "fix" prompt receives.
    """
    check_source_is_safe(source)
    tectonic = _tectonic_path()

    with tempfile.TemporaryDirectory() as tmp_dir:
        tex_path = Path(tmp_dir) / "resume.tex"
        tex_path.write_text(source, encoding="utf-8")

        try:
            result = subprocess.run(
                [tectonic, str(tex_path)],
                cwd=tmp_dir,
                capture_output=True,
                text=True,
                timeout=COMPILE_TIMEOUT,
            )
        except subprocess.TimeoutExpired as error:
            raise LatexCompileError("LaTeX compilation timed out.") from error

        produced_pdf = Path(tmp_dir) / "resume.pdf"
        if result.returncode != 0 or not produced_pdf.exists():
            log_tail = (result.stderr or result.stdout or "").strip()
            log_tail = "\n".join(log_tail.splitlines()[-40:])
            raise LatexCompileError(log_tail or "LaTeX compilation failed with no output.")

        Path(output_pdf_path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(produced_pdf, output_pdf_path)

    return output_pdf_path


def count_pdf_pages(pdf_path: str) -> int:
    """Return the number of pages in a PDF (used to enforce the one-page resume)."""
    return len(PdfReader(pdf_path).pages)
