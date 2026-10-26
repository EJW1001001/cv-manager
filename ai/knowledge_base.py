from pathlib import Path

BASE_DOCUMENT_PATH = "storage/base_document.tex"
CHARACTERISTICS_DOCUMENT_PATH = "storage/characteristics_document.md"


def _read_text(path):
    file_path = Path(path)
    if not file_path.exists():
        return ""
    return file_path.read_text(encoding="utf-8")


def _write_text(path, text):
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(text, encoding="utf-8")


def load_base_document(path=BASE_DOCUMENT_PATH):
    return _read_text(path)


def load_characteristics_document(path=CHARACTERISTICS_DOCUMENT_PATH):
    return _read_text(path)


def save_base_document(text, path=BASE_DOCUMENT_PATH):
    _write_text(path, text)


def save_characteristics_document(text, path=CHARACTERISTICS_DOCUMENT_PATH):
    _write_text(path, text)
