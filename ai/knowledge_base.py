"""Read/write the two knowledge-base documents the resume generator is grounded on.

* ``storage/base_document.tex`` - the candidate's LaTeX CV template (preamble + header
  are copied verbatim by the LLM; the body sections are rewritten per job).
* ``storage/characteristics_document.md`` - the full catalogue of skills, projects and
  experience the LLM may draw from.

Both are edited from the Resume Generator's Documents tab. Paths are relative to the
working directory, so the backend must be started from the repository root.
"""

from pathlib import Path

BASE_DOCUMENT_PATH = "storage/base_document.tex"
CHARACTERISTICS_DOCUMENT_PATH = "storage/characteristics_document.md"


def _read_text(path: str) -> str:
    """Return the file's text, or ``""`` when it does not exist yet."""
    file_path = Path(path)
    if not file_path.exists():
        return ""
    return file_path.read_text(encoding="utf-8")


def _write_text(path: str, text: str) -> None:
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(text, encoding="utf-8")


def load_base_document(path: str = BASE_DOCUMENT_PATH) -> str:
    """Return the LaTeX CV template."""
    return _read_text(path)


def load_characteristics_document(path: str = CHARACTERISTICS_DOCUMENT_PATH) -> str:
    """Return the Markdown characteristics document."""
    return _read_text(path)


def save_base_document(text: str, path: str = BASE_DOCUMENT_PATH) -> None:
    """Overwrite the LaTeX CV template."""
    _write_text(path, text)


def save_characteristics_document(text: str, path: str = CHARACTERISTICS_DOCUMENT_PATH) -> None:
    """Overwrite the Markdown characteristics document."""
    _write_text(path, text)
