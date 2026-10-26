"""Output paths for generated resumes and the DOCX renderer.

The PDF comes from LaTeX (see :mod:`ai.latex_compiler`); the DOCX is rendered here from
the structured resume JSON with ``python-docx`` because many application portals only
accept Word files.
"""

from pathlib import Path
from typing import Any

OUTPUT_DIR = "storage/generated_resumes"


def _ensure_output_dir():
    Path(OUTPUT_DIR).mkdir(parents=True, exist_ok=True)


def output_paths(draft_id: int | str, timestamp: str) -> tuple[str, str]:
    """Return ``(pdf_path, docx_path)`` for a draft under ``storage/generated_resumes``.

    A timestamp is part of the name so each refinement gets new files and the browser
    never shows a cached old PDF.
    """
    _ensure_output_dir()
    base = f"{draft_id}_{timestamp}"
    return (
        str(Path(OUTPUT_DIR) / f"{base}.pdf"),
        str(Path(OUTPUT_DIR) / f"{base}.docx"),
    )


def _text(value: Any) -> str:
    return value if isinstance(value, str) else str(value or "")


def _add_bold_paragraph(document: Any, text: str) -> None:
    """Add a paragraph whose text is bold.

    ``Paragraph`` has no ``bold`` property (setting one is silently ignored); bold is a
    run-level attribute.
    """
    document.add_paragraph().add_run(text).bold = True


def _docx_bullets(document: Any, bullets: list[Any] | None) -> None:
    for bullet in bullets or []:
        document.add_paragraph(_text(bullet), style="List Bullet")


def render_docx(resume_json: dict[str, Any], output_path: str) -> str:
    """Render the structured resume JSON to a simple, ATS-friendly DOCX.

    Missing or empty sections are skipped, so partial LLM output still renders.

    Returns:
        ``output_path``.
    """
    from docx import Document

    _ensure_output_dir()
    document = Document()

    personal_information = resume_json.get("personal_information") or {}
    name = _text(personal_information.get("full_name") or personal_information.get("name"))
    document.add_heading(name or "Resume", level=0)

    contact_bits = [
        _text(personal_information.get("email")),
        _text(personal_information.get("phone")),
        _text(personal_information.get("location")),
    ]
    contact_line = " | ".join(bit for bit in contact_bits if bit)
    if contact_line:
        document.add_paragraph(contact_line)

    link_bits = [
        _text(personal_information.get("linkedin_url")),
        _text(personal_information.get("github_url")),
    ]
    link_line = " | ".join(bit for bit in link_bits if bit)
    if link_line:
        document.add_paragraph(link_line)

    summary = resume_json.get("summary")
    if summary:
        document.add_heading("Summary", level=1)
        document.add_paragraph(_text(summary))

    skills = resume_json.get("skills")
    if skills:
        document.add_heading("Skills", level=1)
        document.add_paragraph(", ".join(_text(skill) for skill in skills))

    experience = resume_json.get("experience") or []
    if experience:
        document.add_heading("Experience", level=1)
        for entry in experience:
            entry = entry or {}
            heading = " — ".join(
                part for part in [_text(entry.get("role")), _text(entry.get("company"))] if part
            )
            dates = _text(entry.get("dates"))
            line = heading + (f" ({dates})" if dates else "")
            if line:
                _add_bold_paragraph(document, line)
            _docx_bullets(document, entry.get("bullets"))

    projects = resume_json.get("projects") or []
    if projects:
        document.add_heading("Projects", level=1)
        for entry in projects:
            entry = entry or {}
            name = _text(entry.get("name"))
            if name:
                _add_bold_paragraph(document, name)
            description = _text(entry.get("description"))
            if description:
                document.add_paragraph(description)
            _docx_bullets(document, entry.get("bullets"))

    education = resume_json.get("education") or []
    if education:
        document.add_heading("Education", level=1)
        for entry in education:
            entry = entry or {}
            line_parts = [_text(entry.get("degree")), _text(entry.get("institution"))]
            line = " — ".join(part for part in line_parts if part)
            dates = _text(entry.get("dates"))
            if dates:
                line += f" ({dates})"
            if line:
                document.add_paragraph(line)

    certifications = resume_json.get("certifications")
    if certifications:
        document.add_heading("Certifications", level=1)
        document.add_paragraph(", ".join(_text(item) for item in certifications))

    languages = resume_json.get("languages")
    if languages:
        document.add_heading("Languages", level=1)
        document.add_paragraph(", ".join(_text(item) for item in languages))

    document.save(output_path)
    return output_path
