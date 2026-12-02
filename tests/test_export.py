"""Assembling pages into a PDF.

The case that matters: a page removed earlier in the session frees up its
index, a later scan reuses it, and two live pages then share the same
``page.index``. ``_materialise`` used to name its rendered temp file after
that index, so the second page silently overwrote the first in the shared
tmpdir and the PDF ended up with one page twice and the other missing.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from PIL import Image

from sheaf.export import Compression, ExportError, document_dpi, export_pdf
from sheaf.pages import Page

PAGE_PATTERN = re.compile(rb"/Type\s*/Page[^s]")


def _png(path: Path, shade: int) -> Path:
    Image.new("L", (80, 120), shade).save(path)
    return path


def test_materialise_names_do_not_collide_when_page_index_repeats(tmp_path: Path):
    # Simulates: scan a,b,c; delete b; scan d. d's Page.index (3) matches c's,
    # because PageStore.add sizes the new index off len(pages). Both need
    # rendering (rotation set) so both go through _materialise.
    c = Page(path=_png(tmp_path / "c.png", 30), index=3, rotation=90)
    d = Page(path=_png(tmp_path / "d.png", 200), index=3, rotation=90)

    from sheaf.export import _materialise

    workdir = tmp_path / "work"
    workdir.mkdir()
    first = _materialise(c, workdir, 1)
    second = _materialise(d, workdir, 2)

    assert first != second
    assert first.exists() and second.exists()


def test_export_pdf_keeps_every_page_after_an_index_collision(tmp_path: Path):
    c = Page(path=_png(tmp_path / "c.png", 30), index=3, rotation=90)
    d = Page(path=_png(tmp_path / "d.png", 200), index=3, rotation=90)
    a = Page(path=_png(tmp_path / "a.png", 10), index=1)

    destination = tmp_path / "out.pdf"
    export_pdf([a, c, d], destination, dpi=300)

    data = destination.read_bytes()
    assert len(PAGE_PATTERN.findall(data)) == 3


def test_document_dpi_takes_the_first_page():
    pages = [
        Page(path=Path("/tmp/a.png"), index=1, dpi=300),
        Page(path=Path("/tmp/b.png"), index=2, dpi=600),
    ]
    assert document_dpi(pages) == 300


def test_document_dpi_falls_back_when_empty():
    assert document_dpi([]) == 300


def test_export_pdf_raises_on_no_pages(tmp_path: Path):
    with pytest.raises(ExportError):
        export_pdf([], tmp_path / "out.pdf", dpi=300)


# -- compressed export (Paperless uploads) -----------------------------------
MEDIABOX = re.compile(rb"/MediaBox\s*\[\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*\]")


def _noisy(path: Path, mode: str, size: tuple[int, int] = (600, 900)) -> Path:
    """Scanner-like noise: what makes a lossless gray page several MB."""
    import random

    rng = random.Random(1)
    image = Image.new("L", size)
    image.putdata([rng.randint(200, 255) for _ in range(size[0] * size[1])])
    image.convert(mode).save(path)
    return path


def _mediaboxes(pdf: Path) -> list[tuple[float, float]]:
    return [
        (float(x1) - float(x0), float(y1) - float(y0))
        for x0, y0, x1, y1 in MEDIABOX.findall(pdf.read_bytes())
    ]


@pytest.mark.parametrize("mode", ["L", "RGB"])
def test_compressed_export_is_smaller_and_the_same_physical_size(tmp_path: Path, mode: str):
    page = Page(path=_noisy(tmp_path / "p.png", mode), index=1, dpi=300)
    lossless = export_pdf([page], tmp_path / "lossless.pdf", dpi=300)
    small = export_pdf([page], tmp_path / "small.pdf", dpi=300, compression=Compression())

    assert b"/DCTDecode" in small.read_bytes()
    assert small.stat().st_size < lossless.stat().st_size / 3
    [(w0, h0)] = _mediaboxes(lossless)
    [(w1, h1)] = _mediaboxes(small)
    # 600 x 900 px at 300 dpi is 144 x 216 pt, downsampled to 200 dpi or not.
    assert (w0, h0) == pytest.approx((144.0, 216.0))
    assert (w1, h1) == pytest.approx((w0, h0), abs=0.5)


def test_compressed_export_keeps_cropped_and_rotated_geometry(tmp_path: Path):
    page = Page(path=_noisy(tmp_path / "p.png", "L"), index=1, dpi=300, rotation=90)
    small = export_pdf([page], tmp_path / "small.pdf", dpi=300, compression=Compression())
    [(w, h)] = _mediaboxes(small)
    assert (w, h) == pytest.approx((216.0, 144.0), abs=0.5)


def test_compressed_export_never_upsamples(tmp_path: Path):
    page = Page(path=_noisy(tmp_path / "p.png", "L"), index=1, dpi=150)
    small = export_pdf(
        [page], tmp_path / "small.pdf", dpi=150, compression=Compression(max_dpi=200)
    )
    [(w, h)] = _mediaboxes(small)
    assert (w, h) == pytest.approx((288.0, 432.0), abs=0.5)


def test_compressed_export_leaves_lineart_alone(tmp_path: Path):
    lineart = Page(path=_noisy(tmp_path / "l.png", "1"), index=1, dpi=300)
    gray = Page(path=_noisy(tmp_path / "g.png", "L"), index=2, dpi=300)
    small = export_pdf(
        [lineart, gray], tmp_path / "small.pdf", dpi=300, compression=Compression()
    )

    data = small.read_bytes()
    assert data.count(b"/DCTDecode") == 1  # the gray page only
    # Both pages still measure 144 x 216 pt, though only one was downsampled.
    assert _mediaboxes(small) == [
        pytest.approx((144.0, 216.0), abs=0.5),
        pytest.approx((144.0, 216.0), abs=0.5),
    ]


def test_uncompressed_export_stays_lossless(tmp_path: Path):
    page = Page(path=_noisy(tmp_path / "p.png", "L"), index=1, dpi=300)
    data = export_pdf([page], tmp_path / "out.pdf", dpi=300).read_bytes()
    assert b"/DCTDecode" not in data
    assert b"/FlateDecode" in data
