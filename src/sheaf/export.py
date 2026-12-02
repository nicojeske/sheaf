"""Assembling scanned PNGs into a PDF, or copying them out as images."""

from __future__ import annotations

import shutil
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from .pages import Page


class ExportError(RuntimeError):
    pass


#: Defaults for Compression, at module level so config.py can use them too (a
#: slots dataclass' class attributes are descriptors, not the default values).
#: Measured on real 300 dpi receipts: a 4.7 MB lossless page comes out around
#: 0.55 MB, still sharp enough to read and OCR.
DEFAULT_JPEG_QUALITY = 75
DEFAULT_MAX_DPI = 200


@dataclass(frozen=True, slots=True)
class Compression:
    """Lossy settings for a PDF that has to be small rather than archival.

    Used for Paperless uploads only: what Paperless receives is passed to an
    AI service with a file size limit, and a lossless 300 dpi gray page is
    several megabytes of scanner noise. Saving a PDF locally stays lossless.
    """

    jpeg_quality: int = DEFAULT_JPEG_QUALITY
    #: Pages scanned above this are downsampled to it. Pages at or below it
    #: are left at their native resolution — never upsampled.
    max_dpi: int = DEFAULT_MAX_DPI


def document_dpi(pages: Sequence[Page]) -> int:
    """The dpi a document made of ``pages`` should be laid out at.

    All pages from one scan run share a resolution (``ScanSettings`` is
    frozen for the duration of a job, see ``window._on_page_scanned``), so the
    first page's is authoritative. Falls back to 300 for an empty sequence
    rather than raising — callers that also validate ``pages`` non-empty (for
    the actual export) get their own error message first.
    """
    for page in pages:
        return page.dpi
    return 300


def export_pdf(
    pages: Sequence[Page],
    destination: Path,
    dpi: int,
    *,
    compression: Compression | None = None,
) -> Path:
    """Assemble ``pages`` into a PDF at ``destination``.

    Without ``compression`` the scans stay lossless: img2pdf embeds the PNG
    data as-is rather than re-encoding. With it, gray and colour pages are
    downsampled to ``compression.max_dpi`` and stored as JPEG (which img2pdf
    also embeds as-is, as DCTDecode). The physical page size comes from an
    explicit dpi rather than the PNG's pHYs chunk, so a PDF page always
    measures what was actually scanned — or, once a page has been cropped,
    what is left of it — compressed or not.
    """
    import img2pdf

    if not pages:
        raise ExportError("There are no pages to save.")

    with tempfile.TemporaryDirectory(prefix="scanner-pdf-") as tmp:
        if compression is None:
            sources = [
                _materialise(page, Path(tmp), position)
                for position, page in enumerate(pages, start=1)
            ]
            layout = img2pdf.get_fixed_dpi_layout_fun((dpi, dpi))
        else:
            sources = [
                _materialise_compressed(page, Path(tmp), position, compression, dpi=dpi)
                for position, page in enumerate(pages, start=1)
            ]
            # Not a fixed dpi: a downsampled JPEG and a full-resolution
            # lineart PNG can share one document, so each file carries its
            # own dpi (written by _materialise_compressed) and the default
            # layout sizes every page from that.
            layout = img2pdf.default_layout_fun
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            with destination.open("wb") as fh:
                img2pdf.convert([str(p) for p in sources], layout_fun=layout, outputstream=fh)
        except Exception as exc:  # img2pdf raises a variety of types
            raise ExportError(f"Could not write the PDF: {exc}") from exc
    return destination


def export_images(pages: Sequence[Page], directory: Path, *, stem: str = "scan") -> list[Path]:
    """Write each page out as a PNG, applying its crop and rotation."""
    if not pages:
        raise ExportError("There are no pages to save.")

    directory.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for position, page in enumerate(pages, start=1):
        target = directory / f"{stem}-{position:04d}.png"
        if _needs_rendering(page):
            _render_to(page, target)
        else:
            shutil.copy2(page.path, target)
        written.append(target)
    return written


def _needs_rendering(page: Page) -> bool:
    """Whether the scan on disk is already what should be exported."""
    return bool(page.rotation) or page.effective_crop is not None


def _materialise(page: Page, workdir: Path, position: int) -> Path:
    """The file to hand to img2pdf: the original unless it needs transforming.

    Named by ``position`` (the page's slot in this export), not ``page.index``
    (its slot in the scan run that produced it): a page removed earlier in the
    session lets a later scan reuse its index, and two pages sharing a temp
    filename in ``workdir`` means the second silently overwrites the first.
    """
    if not _needs_rendering(page):
        return page.path
    target = workdir / f"{position:04d}.png"
    _render_to(page, target)
    return target


def _materialise_compressed(
    page: Page, workdir: Path, position: int, compression: Compression, *, dpi: int
) -> Path:
    """The file to hand to img2pdf for a compressed export, scanned at ``dpi``.

    Lineart (mode "1") is passed through as PNG at full resolution: a bilevel
    image is already tiny under Flate, JPEG would smear its edges and make it
    bigger, and downsampling breaks up thin strokes. Everything else becomes
    a JPEG, downsampled to ``compression.max_dpi`` if it was scanned finer.
    Either way the file records the dpi it is now at, which is what the
    caller's layout reads. Named by ``position`` for the same reason as
    ``_materialise``.
    """
    from . import imaging

    image = imaging.render(page.path, crop=page.effective_crop, rotation=page.rotation)
    if image.mode == "1":
        target = workdir / f"{position:04d}.png"
        image.save(target, format="PNG", dpi=(dpi, dpi))
        return target

    if image.mode not in ("L", "RGB"):
        image = image.convert("RGB")
    out_dpi = min(dpi, compression.max_dpi)
    if out_dpi < dpi:
        from PIL import Image

        scale = out_dpi / dpi
        size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
        image = image.resize(size, Image.Resampling.LANCZOS)
    target = workdir / f"{position:04d}.jpg"
    image.save(
        target,
        format="JPEG",
        quality=compression.jpeg_quality,
        optimize=True,
        dpi=(out_dpi, out_dpi),
    )
    return target


def _render_to(page: Page, target: Path) -> None:
    from . import imaging

    rendered = imaging.render(page.path, crop=page.effective_crop, rotation=page.rotation)
    rendered.save(target, format="PNG")
