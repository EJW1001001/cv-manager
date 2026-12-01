"""Output paths for generated resume PDFs.

The PDF comes from LaTeX (see :mod:`ai.latex_compiler`). Generated PDFs live in the same
folder as uploaded resumes (``storage/resumes``), so there is a single place for CV files.
"""

from pathlib import Path

OUTPUT_DIR = "storage/resumes"


def output_path(draft_id: int | str, timestamp: str) -> str:
    """Return the PDF path for a draft under ``storage/resumes``.

    A timestamp is part of the name so each refinement gets a new file and the browser
    never shows a cached old PDF.
    """
    Path(OUTPUT_DIR).mkdir(parents=True, exist_ok=True)
    return str(Path(OUTPUT_DIR) / f"draft_{draft_id}_{timestamp}.pdf")
