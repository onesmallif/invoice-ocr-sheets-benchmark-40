"""PDF rendering (headless Chrome), ISO 32000-1 incremental XML attachment, and realistic scan synthesis."""

from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

_CHROME_CANDIDATES = (
    os.getenv("CHROME_BIN", ""),
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    shutil.which("google-chrome") or "",
    shutil.which("chromium") or "",
    shutil.which("chromium-browser") or "",
)


def find_chrome_binary() -> str:
    for cand in _CHROME_CANDIDATES:
        if cand and Path(cand).exists():
            return cand
    raise RuntimeError(
        "Headless Chrome/Chromium is required to render commercial PDF templates. "
        "Set CHROME_BIN or install Google Chrome / Chromium."
    )


def render_html_to_pdf(html: str, chrome_bin: str) -> bytes:
    """Render UTF-8 HTML/CSS to a crisp vector PDF via headless Chrome."""
    with tempfile.TemporaryDirectory() as tmpdir:
        html_path = Path(tmpdir) / "invoice.html"
        pdf_path = Path(tmpdir) / "invoice.pdf"
        html_path.write_text(html, encoding="utf-8")
        subprocess.run(
            [
                chrome_bin,
                "--headless=new",
                "--disable-gpu",
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--no-pdf-header-footer",
                f"--print-to-pdf={pdf_path}",
                html_path.as_uri(),
            ],
            check=True,
            capture_output=True,
            timeout=30,
        )
        return pdf_path.read_bytes()


def attach_xml_incremental(
    pdf_bytes: bytes,
    *,
    filename: str,
    xml_bytes: bytes,
    af_relationship: str = "Data",
) -> bytes:
    """Attach an embedded CII XML stream to an existing PDF 1.4 via ISO 32000-1 incremental update.

    Preserves the original Chrome-rendered visual pages untouched while adding ``/AF`` and
    ``/Names/EmbeddedFiles`` to the PDF Catalog so pdfplumber, Adobe Acrobat, and EN16931
    validators read both visual pages and embedded XML natively.
    """
    # Parse last trailer & startxref
    startxref_matches = list(re.finditer(rb"startxref\s+(\d+)\s+%%EOF", pdf_bytes))
    if not startxref_matches:
        raise ValueError("Cannot locate startxref in base PDF.")
    prev_xref = int(startxref_matches[-1].group(1))

    trailer_matches = list(re.finditer(rb"trailer\s*<<([\s\S]*?)>>", pdf_bytes))
    if not trailer_matches:
        raise ValueError("Cannot locate trailer dictionary in base PDF.")
    trailer_dict = trailer_matches[-1].group(1)

    size_m = re.search(rb"/Size\s+(\d+)", trailer_dict)
    root_m = re.search(rb"/Root\s+(\d+)\s+0\s+R", trailer_dict)
    info_m = re.search(rb"/Info\s+(\d+)\s+0\s+R", trailer_dict)
    if not size_m or not root_m:
        raise ValueError("Trailer missing /Size or /Root.")

    old_size = int(size_m.group(1))
    root_id = int(root_m.group(1))
    info_ref = f"/Info {int(info_m.group(1))} 0 R ".encode("ascii") if info_m else b""

    # Locate existing Catalog object body to clone its entries (e.g. /Pages, /StructTreeRoot, /MarkInfo)
    cat_pat = re.compile(rf"(?:^|\n){root_id} 0 obj\s*<<([\s\S]*?)>>\s*endobj".encode("ascii"))
    cat_m = cat_pat.search(pdf_bytes)
    if not cat_m:
        raise ValueError(f"Cannot locate Catalog object {root_id} 0 obj.")
    cat_inner = cat_m.group(1).strip()
    # Remove any existing /Names or /AF entries before injecting ours
    cat_inner = re.sub(rb"/Names\s+\d+\s+0\s+R", b"", cat_inner)
    cat_inner = re.sub(rb"/AF\s*\[[^\]]*\]", b"", cat_inner)

    ef_id = old_size
    filespec_id = old_size + 1
    names_id = old_size + 2
    new_size = old_size + 3

    esc_name = filename.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    ef_body = (
        f"<< /Type /EmbeddedFile /Subtype /text#2Fxml /Length {len(xml_bytes)} >>\nstream\n".encode("ascii")
        + xml_bytes
        + b"\nendstream"
    )
    filespec_body = (
        f"<< /Type /Filespec /F ({esc_name}) /UF ({esc_name}) "
        f"/AFRelationship /{af_relationship} /Desc (Embedded UN/CEFACT CII e-Invoice XML) "
        f"/EF << /F {ef_id} 0 R /UF {ef_id} 0 R >> >>"
    ).encode("ascii")
    names_body = f"<< /EmbeddedFiles << /Names [ ({esc_name}) {filespec_id} 0 R ] >> >>".encode("ascii")
    updated_root_body = (
        b"<< "
        + cat_inner
        + f" /Names {names_id} 0 R /AF [ {filespec_id} 0 R ] >>".encode("ascii")
    )

    out = bytearray(pdf_bytes)
    if not out.endswith(b"\n"):
        out.extend(b"\n")

    new_offsets: dict[int, int] = {}
    for obj_id, body in (
        (root_id, updated_root_body),
        (ef_id, ef_body),
        (filespec_id, filespec_body),
        (names_id, names_body),
    ):
        new_offsets[obj_id] = len(out)
        out.extend(f"{obj_id} 0 obj\n".encode("ascii") + body + b"\nendobj\n")

    new_xref_pos = len(out)
    out.extend(b"xref\n")
    # Subsection 1: updated Catalog object
    out.extend(f"{root_id} 1\n{new_offsets[root_id]:010d} 00000 n \n".encode("ascii"))
    # Subsection 2: 3 newly appended attachment objects
    out.extend(f"{ef_id} 3\n".encode("ascii"))
    for oid in (ef_id, filespec_id, names_id):
        out.extend(f"{new_offsets[oid]:010d} 00000 n \n".encode("ascii"))

    out.extend(
        (
            f"trailer\n<< /Size {new_size} /Root {root_id} 0 R ".encode("ascii")
            + info_ref
            + f"/Prev {prev_xref} >>\nstartxref\n{new_xref_pos}\n%%EOF\n".encode("ascii")
        )
    )
    return bytes(out)


def convert_pdf_to_realistic_scan(
    pdf_bytes: bytes,
    *,
    stamp_text: str = "RECEIVED",
    skew_degrees: float = 0.75,
    seed: int = 42,
) -> bytes:
    """Rasterize a vector PDF into a realistic slightly skewed, stamped scanned-image PDF.

    Requires ``pypdfium2`` and ``Pillow``; if unavailable, returns the original PDF bytes unchanged.
    """
    try:
        import random

        import pypdfium2 as pdfium
        from PIL import Image, ImageDraw, ImageFilter, ImageFont
    except ImportError as exc:
        raise RuntimeError(
            "pypdfium2 and Pillow are required to rasterize realistic scanned PDFs. "
            "Install them before regenerating the corpus."
        ) from exc

    rng = random.Random(seed)
    doc = pdfium.PdfDocument(pdf_bytes)
    jpeg_pages: list[tuple[bytes, int, int]] = []

    for i in range(len(doc)):
        pil_img = doc[i].render(scale=2.0).to_pil().convert("RGB")
        w, h = pil_img.size

        # 1. Warm subtle off-white paper tint + light scanner speckle
        tint = Image.new("RGB", (w, h), (251, 249, 244))
        pil_img = Image.blend(pil_img, tint, 0.14)

        # 2. Realistic angled rubber stamp on Page 1 ("RECEIVED" / "PAID" / "受領済")
        if i == 0 and stamp_text:
            overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            draw = ImageDraw.Draw(overlay)
            box_w, box_h = 260, 74
            stamp = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 0))
            sdraw = ImageDraw.Draw(stamp)
            color = (180, 32, 32, 145)
            sdraw.rounded_rectangle([4, 4, box_w - 5, box_h - 5], radius=8, outline=color, width=4)
            sdraw.rounded_rectangle([10, 10, box_w - 11, box_h - 11], radius=5, outline=color, width=2)
            try:
                font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 28)
            except OSError:
                font = ImageFont.load_default()
            bbox = sdraw.textbbox((0, 0), stamp_text, font=font)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
            sdraw.text(((box_w - tw) // 2, (box_h - th) // 2 - 2), stamp_text, fill=color, font=font)
            rotated_stamp = stamp.rotate(-14, expand=True, resample=Image.Resampling.BICUBIC)
            overlay.paste(rotated_stamp, (w - rotated_stamp.width - 70, int(h * 0.24)), rotated_stamp)
            pil_img = Image.alpha_composite(pil_img.convert("RGBA"), overlay).convert("RGB")

        # 3. Slight scanner skew + subtle optical softening
        angle = skew_degrees if (i % 2 == 0) else -skew_degrees * 0.8
        pil_img = pil_img.rotate(angle, expand=False, fillcolor=(244, 242, 237), resample=Image.Resampling.BICUBIC)
        pil_img = pil_img.filter(ImageFilter.GaussianBlur(radius=0.35))

        # Light scan-dust micro specks (deterministic)
        px = pil_img.load()
        for _ in range(90):
            sx = rng.randrange(0, w)
            sy = rng.randrange(0, h)
            g = rng.randrange(155, 215)
            px[sx, sy] = (g, g, g)

        buf = io.BytesIO()
        pil_img.save(buf, format="JPEG", quality=82, optimize=True)
        jpeg_pages.append((buf.getvalue(), w, h))

    return _wrap_jpegs_as_pdf(jpeg_pages)


def _wrap_jpegs_as_pdf(jpegs: list[tuple[bytes, int, int]]) -> bytes:
    """Wrap one or more JPEG images cleanly into a standard PDF 1.4 scanned document."""
    objects: list[bytes] = []
    page_ids: list[int] = []
    next_id = 3
    per_page_objs: list[tuple[int, bytes, bytes, bytes]] = []

    for jpg_bytes, w, h in jpegs:
        # Scale to US Letter / A4 points preserving aspect ratio
        pt_w = 595.28
        pt_h = round(pt_w * (h / w), 2)
        img_id = next_id
        content_id = next_id + 1
        page_id = next_id + 2
        next_id += 3
        page_ids.append(page_id)

        img_obj = (
            f"<< /Type /XObject /Subtype /Image /Width {w} /Height {h} "
            f"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length {len(jpg_bytes)} >>\n"
            "stream\n"
        ).encode("ascii") + jpg_bytes + b"\nendstream"
        content_stream = f"q {pt_w} 0 0 {pt_h} 0 0 cm /Im0 Do Q\n".encode("ascii")
        content_obj = (
            f"<< /Length {len(content_stream)} >>\nstream\n".encode("ascii")
            + content_stream
            + b"\nendstream"
        )
        page_obj = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {pt_w} {pt_h}] "
            f"/Resources << /XObject << /Im0 {img_id} 0 R >> >> /Contents {content_id} 0 R >>"
        ).encode("ascii")
        per_page_objs.append((img_id, img_obj, content_obj, page_obj))

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("ascii"))
    for _img_id, img_obj, content_obj, page_obj in per_page_objs:
        objects.extend([img_obj, content_obj, page_obj])

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = []
    for num, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{num} 0 obj\n".encode("ascii") + obj + b"\nendobj\n")

    xref_pos = len(out)
    size = len(objects) + 1
    out.extend(f"xref\n0 {size}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
    return bytes(out)
