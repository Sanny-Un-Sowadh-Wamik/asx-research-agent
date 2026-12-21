"""PDF to text with page references (pypdf). Whitespace is normalised; page numbers are 1-based."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader


@dataclass
class Document:
    path: str
    title: str
    sha256: str
    pages: list[str]

    def page(self, n: int) -> str:
        return self.pages[n - 1]

    @property
    def n_pages(self) -> int:
        return len(self.pages)


def clean(t: str) -> str:
    t = (
        t.replace("\u2013", "-")
        .replace("\u2014", "-")
        .replace("\u2019", "'")
        .replace("\u2018", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
    )
    t = re.sub("[\ue000-\uf8ff\u200b\ufeff]", "", t)  # private-use bullet glyphs, zero-width chars
    return re.sub(r"\s+", " ", t.replace("\xa0", " ")).strip()


def load_pdf(path: Path, title: str | None = None) -> Document:
    data = path.read_bytes()
    reader = PdfReader(str(path))
    pages = []
    for p in reader.pages:
        try:
            pages.append(clean(p.extract_text() or ""))
        except Exception:
            pages.append("")
    return Document(str(path), title or path.stem, hashlib.sha256(data).hexdigest(), pages)
