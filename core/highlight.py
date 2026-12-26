"""Draw a clause's box on its page."""
import pypdfium2 as pdfium
from PIL import Image, ImageDraw

from .docai import Block


def highlight(pdf: bytes, block: Block, colour: str = "#d92d20", scale: float = 2.0) -> Image.Image:
    doc = pdfium.PdfDocument(pdf)
    try:
        page = doc[block.page - 1].render(scale=scale).to_pil().convert("RGB")
    finally:
        doc.close()
    if block.bbox is None:
        return page
    w, h = page.size
    pad = 0.006
    x1, y1, x2, y2 = block.bbox
    box = [max(0, x1 - pad) * w, max(0, y1 - pad) * h, min(1, x2 + pad) * w, min(1, y2 + pad) * h]
    tint = Image.new("RGB", page.size, colour)
    mask = Image.new("L", page.size, 0)
    ImageDraw.Draw(mask).rectangle(box, fill=45)
    page.paste(tint, mask=mask)
    ImageDraw.Draw(page).rectangle(box, outline=colour, width=max(3, w // 300))
    return page
