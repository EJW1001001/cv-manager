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
    pass


def _tectonic_path():
    system_path = shutil.which("tectonic")
    if system_path:
        return system_path
    for bundled_path in (BUNDLED_TECTONIC, WINDOWS_BUNDLED_TECTONIC):
        if bundled_path.exists():
            return str(bundled_path)
    raise LatexCompileError(
        "Tectonic (LaTeX engine) was not found on PATH or at bin/tectonic."
    )


def compile_latex(source, output_pdf_path):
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


def count_pdf_pages(pdf_path):
    return len(PdfReader(pdf_path).pages)
