"""Output paths for generated resume PDFs.

The PDF comes from LaTeX (see :mod:`ai.latex_compiler`). Generated PDFs live in the same
folder as uploaded resumes (the caller's per-user ``resumes`` folder), so there is a single
place for each user's CV files.
"""

from pathlib import Path


def output_path(draft_id: int | str, timestamp: str, output_dir: str | Path) -> str:
    """Return the PDF path for a draft under ``output_dir`` (created if missing).

    A timestamp is part of the name so each refinement gets a new file and the browser
    never shows a cached old PDF.
    """
    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    return str(directory / f"draft_{draft_id}_{timestamp}.pdf")
