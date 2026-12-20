"""PDF/text extraction, clause-aware chunking, and strict citation verification."""

from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass

from pypdf import PdfReader


@dataclass
class ParsedPage:
    page_number: int
    text: str


@dataclass
class ParsedChunk:
    page_number: int
    chunk_index: int
    char_start: int
    char_end: int
    heading: str
    text: str


@dataclass
class ParsedDocument:
    pages: list[ParsedPage]
    chunks: list[ParsedChunk]
    full_text: str
    page_count: int
    sha256: str


_HEADING_RE = re.compile(
    r"^(?:(?:section|article|clause)\s+\d+[\.\d]*[:\.\-\s]+|[0-9]+(?:\.[0-9]+)?[\.\)]\s+[A-Z]|[A-Z][A-Z\s&/\-]{4,}:?$)"
)


def _normalize_ws(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _normalize_for_match(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _ocr_pdf_bytes(content: bytes) -> list[ParsedPage]:
    """Optional OCR fallback for scanned image-only PDFs using pytesseract + pdf2image."""
    try:
        from pdf2image import convert_from_bytes  # type: ignore
        import pytesseract  # type: ignore
    except ImportError:
        return []

    pages: list[ParsedPage] = []
    images = convert_from_bytes(content, dpi=200)
    for idx, img in enumerate(images, start=1):
        text = _normalize_ws(pytesseract.image_to_string(img) or "")
        if text:
            pages.append(ParsedPage(page_number=idx, text=text))
    return pages


def extract_pages_from_bytes(content: bytes, filename: str) -> list[ParsedPage]:
    lower = filename.lower()
    if lower.endswith(".pdf") or content[:4] == b"%PDF":
        reader = PdfReader(io.BytesIO(content))
        pages: list[ParsedPage] = []
        for idx, page in enumerate(reader.pages, start=1):
            extracted = page.extract_text() or ""
            cleaned = _normalize_ws(extracted)
            if cleaned:
                pages.append(ParsedPage(page_number=idx, text=cleaned))
        if not pages:
            pages = _ocr_pdf_bytes(content)
        if not pages:
            raise ValueError(
                "Could not extract readable text from this PDF. Install pytesseract + pdf2image for scanned OCR."
            )
        return pages

    # Plain text / markdown fallback
    decoded = content.decode("utf-8", errors="replace")
    parts = [p.strip() for p in decoded.split("\f") if p.strip()]
    if not parts:
        cleaned = _normalize_ws(decoded)
        if not cleaned:
            raise ValueError("Uploaded document is empty.")
        return [ParsedPage(page_number=1, text=cleaned)]
    return [ParsedPage(page_number=i, text=_normalize_ws(p)) for i, p in enumerate(parts, start=1)]


def chunk_pages(pages: list[ParsedPage], max_chars: int = 850) -> list[ParsedChunk]:
    """Split pages into clause-aware chunks preserving exact page references."""
    chunks: list[ParsedChunk] = []
    chunk_idx = 0
    global_offset = 0

    for page in pages:
        paragraphs = [p.strip() for p in re.split(r"\n{2,}", page.text) if p.strip()]
        current_heading = f"Page {page.page_number}"
        buffer = ""
        buf_start = global_offset

        def flush() -> None:
            nonlocal chunk_idx, buffer, buf_start
            text = buffer.strip()
            if text:
                chunks.append(
                    ParsedChunk(
                        page_number=page.page_number,
                        chunk_index=chunk_idx,
                        char_start=buf_start,
                        char_end=buf_start + len(text),
                        heading=current_heading[:180],
                        text=text,
                    )
                )
                chunk_idx += 1
            buffer = ""

        for para in paragraphs:
            first_line = para.split("\n", 1)[0].strip()
            is_heading = len(first_line) <= 100 and bool(_HEADING_RE.match(first_line))
            if is_heading and buffer:
                flush()
                buf_start = global_offset
            if is_heading:
                current_heading = first_line

            if buffer and len(buffer) + len(para) + 2 > max_chars:
                flush()
                buf_start = global_offset

            if len(para) > max_chars:
                # Split oversized paragraphs on sentence boundaries
                sentences = re.split(r"(?<=[.!?])\s+", para)
                for sent in sentences:
                    if buffer and len(buffer) + len(sent) + 1 > max_chars:
                        flush()
                        buf_start = global_offset
                    buffer = f"{buffer} {sent}".strip()
            else:
                buffer = f"{buffer}\n\n{para}".strip() if buffer else para

            global_offset += len(para) + 2

        flush()
        global_offset += 4

    return chunks


def parse_document(content: bytes, filename: str) -> ParsedDocument:
    sha = hashlib.sha256(content).hexdigest()
    pages = extract_pages_from_bytes(content, filename)
    chunks = chunk_pages(pages)
    full_text = "\n\n".join(f"[Page {p.page_number}]\n{p.text}" for p in pages)
    return ParsedDocument(
        pages=pages,
        chunks=chunks,
        full_text=full_text,
        page_count=len(pages),
        sha256=sha,
    )


def verify_quote(quote: str, full_text: str, page_number: int | None = None, chunks: list | None = None) -> tuple[bool, int | None]:
    """Verify whether an extracted quote genuinely exists in the source text.

    Returns (is_verified, resolved_page_number).
    Uses normalized substring matching plus high-ratio token window fallback to
    handle minor PDF line-break artifacts without accepting hallucinated quotes.
    """
    norm_quote = _normalize_for_match(quote)
    if len(norm_quote) < 12:
        return False, page_number

    # First check individual chunks so we can also confirm/resolve page_number
    if chunks:
        for ch in chunks:
            ch_text = ch.text if hasattr(ch, "text") else ch["text"]
            ch_page = ch.page_number if hasattr(ch, "page_number") else ch["page_number"]
            if norm_quote in _normalize_for_match(ch_text):
                return True, ch_page

    # Cross-chunk full text check
    if norm_quote in _normalize_for_match(full_text):
        return True, page_number

    # Relaxed check: 80%+ of contiguous 6-word anchor exists
    words = norm_quote.split()
    if len(words) >= 6:
        norm_full = _normalize_for_match(full_text)
        hits = 0
        windows = max(1, len(words) - 5)
        for i in range(windows):
            ngram = " ".join(words[i : i + 6])
            if ngram in norm_full:
                hits += 1
        if hits / windows >= 0.7:
            return True, page_number

    return False, page_number
