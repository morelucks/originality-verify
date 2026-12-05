"""Document parsing: extract plain text, strip references section, count words."""
import io
import re

from pypdf import PdfReader

REF_HEADING = re.compile(
    r"^\s*(references|bibliography|works cited|reference list)\s*:?\s*$", re.IGNORECASE
)


def extract_text(filename: str, data: bytes) -> str:
    name = filename.lower()
    if name.endswith(".pdf"):
        reader = PdfReader(io.BytesIO(data))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n".join(pages)
    # treat everything else as utf-8 text (txt, md, docx -> rejected upstream)
    return data.decode("utf-8", errors="replace")


def strip_references(text: str) -> str:
    """Drop the bibliography so proper citations don't inflate the score."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if REF_HEADING.match(line):
            return "\n".join(lines[:i])
    return text


def word_count(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9']+", text))
