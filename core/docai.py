"""Document AI: policy -> text blocks with page numbers and boxes."""
import io
import time
from dataclasses import dataclass

import pypdfium2 as pdfium
from PIL import Image, ImageOps

from .cache import cached
from .config import MAX_PAGES, client

TERMINAL = {"completed", "partially_completed", "failed", "rejected"}
PAGE_FURNITURE = {"header", "footer"}  # repeated on every page; no use even as context
NOT_CLAUSES = PAGE_FURNITURE | {"section-title"}  # can never be proof


@dataclass(frozen=True)
class Block:
    id: str
    page: int  # from 1
    text: str
    bbox: tuple[float, float, float, float] | None  # x1, y1, x2, y2, each 0-1
    kind: str = ""  # Document AI's layout tag; an unknown tag still counts as a clause

    @property
    def is_clause(self) -> bool:
        return self.kind not in NOT_CLAUSES


@dataclass(frozen=True)
class Policy:
    blocks: list[Block]
    page_count: int
    missing_pages: list[int]  # pages we could not read; verdicts must respect this


def to_pdf(files: list[tuple[str, bytes]]) -> bytes:
    """One PDF as is, or one or more photos joined into a PDF."""
    if len(files) == 1 and files[0][1][:5] == b"%PDF-":
        pdf = files[0][1]
    elif any(data[:5] == b"%PDF-" for _, data in files):
        raise ValueError("Upload one PDF, or photos only.")
    else:
        # Phones store rotation as metadata; apply it so boxes line up.
        pages = [ImageOps.exif_transpose(Image.open(io.BytesIO(d))).convert("RGB") for _, d in files]
        buf = io.BytesIO()
        pages[0].save(buf, "PDF", save_all=True, append_images=pages[1:])
        pdf = buf.getvalue()
    if (n := page_count(pdf)) > MAX_PAGES:
        raise ValueError(f"This policy has {n} pages. The limit is {MAX_PAGES}.")
    return pdf


def page_count(pdf: bytes) -> int:
    doc = pdfium.PdfDocument(pdf)
    try:
        return len(doc)
    finally:
        doc.close()


def parse_policy(pdf: bytes, language: str = "en-IN", timeout: int = 300) -> Policy:
    def call():
        api = client().doc_ai
        job = api.parse(
            file=[("policy.pdf", pdf, "application/pdf")], language=language, output_format="json"
        )
        deadline = time.monotonic() + timeout
        while (status := api.get_status(job.job_id)).status not in TERMINAL:
            if time.monotonic() > deadline:
                raise TimeoutError(f"Document AI took longer than {timeout} seconds.")
            time.sleep(2)
        if status.status in {"failed", "rejected"}:
            raise RuntimeError(f"Document AI could not read the policy: {status.error or status.status}")
        result = api.get_results(job.job_id).model_dump(mode="json")
        # Keep only the pages: the rest includes a signed link to the uploaded policy.
        return {"documents": [{"pages": d.get("pages")} for d in result.get("documents") or []]}

    return to_policy(cached("docai", [language, pdf], call), page_count(pdf))


def to_policy(result: dict, pages_total: int) -> Policy:
    blocks, seen = [], set()
    for doc in result.get("documents") or []:
        for page in doc.get("pages") or []:
            found = [b for b in page.get("blocks") or [] if (b.get("text") or "").strip()]
            if not found:
                continue
            seen.add(page["page_num"])
            for b in sorted(found, key=lambda b: b.get("reading_order") or 0):
                box = b.get("bbox_norm")
                blocks.append(
                    Block(
                        f"b{len(blocks) + 1:03d}", page["page_num"], b["text"].strip(),
                        tuple(box) if box else None, b.get("layout_tag") or "",
                    )
                )
    if not any(b.is_clause for b in blocks):
        raise RuntimeError("No clauses were found in this policy.")
    return Policy(blocks, pages_total, [p for p in range(1, pages_total + 1) if p not in seen])
