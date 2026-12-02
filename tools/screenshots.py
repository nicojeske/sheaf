#!/usr/bin/env python3
"""Render the screenshots in docs/screenshots/ from synthetic demo content.

    .venv/bin/python tools/screenshots.py [--out docs/screenshots] [--scale 2]

Nothing here touches the scanner, the network, your config or your keyring:

* The app runs in a private ``gtk4-broadwayd`` display, so no window appears on
  the desktop, with ``XDG_CONFIG_HOME``/``XDG_CACHE_HOME`` pointed at a temp
  dir and libadwaita's portal lookups disabled. The result looks like stock
  GNOME whatever this machine's theme, accent colour or font is.
* Pages are made-up receipts and a letter drawn with Pillow. They go through
  the app's real scan path: ``ScanJob`` is swapped for a subclass that hands
  over the demo PNGs instead of running scanimage, so auto-crop, thumbnails,
  captions and run selection all behave exactly as on a real scan.
* Paperless is a fake uploader that answers with scripted task results, so
  the upload queue shows real states, including a duplicate rejection.

Widgets are rendered in-process (WidgetPaintable → snapshot → GSK cairo
renderer → PNG), not screen-grabbed, so the output is deterministic.
"""

from __future__ import annotations

import argparse
import os
import random
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHILD_FLAG = "SHEAF_SCREENSHOTS_CHILD"
WINDOW_SIZE = (1440, 900)
#: GTK objects that must outlive run_inner (see render's renderer).
_KEEP_ALIVE: list = []


# -- outer process: a private broadway display --------------------------------
def _free_display() -> int:
    """A broadway display number whose port (8080 + n) is free."""
    for n in range(17, 60):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", 8080 + n)) != 0:
                return n
    raise SystemExit("no free broadway display found")


def run_outer(args: argparse.Namespace) -> int:
    broadwayd = shutil.which("gtk4-broadwayd")
    if broadwayd is None:
        raise SystemExit("gtk4-broadwayd not found (it ships with gtk4)")
    display = _free_display()
    daemon = subprocess.Popen(
        [broadwayd, f":{display}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    try:
        time.sleep(0.5)
        with tempfile.TemporaryDirectory(prefix="sheaf-shots-") as home:
            env = {
                k: v
                for k, v in os.environ.items()
                if k not in ("WAYLAND_DISPLAY", "DISPLAY", "GTK_THEME")
            }
            env.update(
                {
                    CHILD_FLAG: "1",
                    "GDK_BACKEND": "broadway",
                    "BROADWAY_DISPLAY": f":{display}",
                    "XDG_CONFIG_HOME": f"{home}/config",
                    "XDG_CACHE_HOME": f"{home}/cache",
                    "ADW_DISABLE_PORTAL": "1",
                    "GSETTINGS_BACKEND": "memory",
                    "GTK_A11Y": "none",
                    "PYTHONPATH": str(ROOT / "src"),
                }
            )
            # The project venv has the app's dependencies; prefer it, so the
            # script also works when started as ./tools/screenshots.py.
            venv = ROOT / ".venv" / "bin" / "python"
            python = str(venv) if venv.exists() else sys.executable
            return subprocess.call([python, __file__, *sys.argv[1:]], env=env)
    finally:
        daemon.terminate()
        daemon.wait(timeout=5)


# -- demo content --------------------------------------------------------------
MM = 300 / 25.4  # pixels per mm at 300 dpi
PAPER = 240  # the P-208II clips paper to a flat 240 (NOTES.md)


def _font(family: str, size_px: float):
    from PIL import ImageFont

    path = subprocess.run(
        ["fc-match", "-f", "%{file}", family],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return ImageFont.truetype(path, round(size_px))


def _scanned(image):
    """Make a clean drawing look like it came off the sensor: soft edges,
    a little noise, paper clipped at 240 like the real thing."""
    from PIL import Image, ImageChops, ImageFilter

    image = image.filter(ImageFilter.GaussianBlur(0.8))
    image = ImageChops.add(image, Image.effect_noise(image.size, 4), 1.0, -128)
    return image.point(lambda v: min(v, PAPER))


def _receipt(spec: dict, rng: random.Random, path: Path) -> None:
    from PIL import Image, ImageDraw

    width = round(80 * MM)
    cols = 38
    mono = _font("DejaVu Sans Mono", 34)
    mono_bold = _font("DejaVu Sans Mono:bold", 34)
    big = _font("DejaVu Sans Mono:bold", 58)
    char_w = mono.getlength("0")
    left = (width - cols * char_w) / 2
    line_h = 46

    lines: list[tuple[str, str]] = []  # (style, text)

    def center(text: str, style: str = "n") -> None:
        lines.append((style, text.center(cols if style != "big" else 22)))

    def lr(a: str, b: str, style: str = "n") -> None:
        lines.append((style, a + b.rjust(cols - len(a))))

    center(spec["shop"], "big")
    lines.append(("gap", ""))
    for row in spec["address"]:
        center(row)
    lines.append(("gap", ""))
    lr("", "EUR")
    total = 0.0
    for name, qty, price in spec["items"]:
        amount = qty * price
        total += amount
        if qty != 1:
            lines.append(("n", f"  {qty} x {price:.2f}"))
        lr(name, f"{amount:.2f} A")
    lines.append(("n", "-" * cols))
    lr("SUMME", f"{total:.2f}", "big-lr")
    lines.append(("n", "=" * cols))
    lr(spec["payment"], f"{total:.2f}")
    lines.append(("gap", ""))
    net = total / 1.07
    lr("MwSt   Netto   Steuer", "Brutto")
    lr(f"A  7%  {net:6.2f}  {total - net:6.2f}", f"{total:.2f}")
    lines.append(("gap", ""))
    lr(spec["date"], spec["time"])
    lr(f"Bon {spec['bon']}", f"Kasse {spec['till']}")
    lines.append(("gap", ""))
    lines.append(("barcode", ""))
    lines.append(("gap", ""))
    center("Vielen Dank für Ihren Einkauf!")
    for extra in spec.get("footer", ()):
        center(extra)

    height = round(10 * MM) + sum(
        {"gap": line_h // 2, "barcode": 150, "big": 76, "big-lr": 62}.get(s, line_h)
        for s, _ in lines
    )
    image = Image.new("L", (width, height), PAPER)
    draw = ImageDraw.Draw(image)
    ink = 52
    y = round(5 * MM)
    for style, text in lines:
        if style == "gap":
            y += line_h // 2
        elif style == "barcode":
            x = width * 0.18
            while x < width * 0.82:
                bar = rng.choice((3, 3, 5, 8))
                draw.rectangle((x, y, x + bar, y + 120), fill=ink)
                x += bar + rng.choice((3, 5, 6))
            y += 150
        elif style == "big":
            text = text.strip()
            draw.text(
                (width / 2 - big.getlength(text) / 2, y), text, font=big, fill=ink
            )
            y += 76
        elif style == "big-lr":
            label, _, amount = text.partition(" ")
            amount = amount.strip()
            draw.text((left, y), label, font=mono_bold, fill=ink)
            bold_big = _font("DejaVu Sans Mono:bold", 44)
            draw.text(
                (left + cols * char_w - bold_big.getlength(amount), y - 6),
                amount,
                font=bold_big,
                fill=ink,
            )
            y += 62
        else:
            draw.text((left, y), text, font=mono, fill=ink)
            y += line_h
    _scanned(image).save(path, dpi=(300, 300))


def _letter(path: Path, page: int) -> None:
    """A two-page utility bill; ``page`` is 1 or 2."""
    from PIL import Image, ImageDraw

    width, height = round(210 * MM), round(297 * MM)
    image = Image.new("L", (width, height), PAPER)
    draw = ImageDraw.Draw(image)
    sans = _font("Noto Sans", 42)
    sans_small = _font("Noto Sans", 30)
    bold = _font("Noto Sans:bold", 44)
    head = _font("Noto Sans:bold", 70)
    ink = 38
    x0 = round(25 * MM)
    right = width - round(20 * MM)

    def paragraphs(texts: list[str], y: int) -> int:
        for para in texts:
            line = ""
            for word in para.split():
                trial = f"{line} {word}".strip()
                if sans.getlength(trial) > right - x0:
                    draw.text((x0, y), line, font=sans, fill=ink)
                    y += 58
                    line = word
                else:
                    line = trial
            draw.text((x0, y), line, font=sans, fill=ink)
            y += 58 + 34
        return y

    def table(rows, y: int, *, bold_rows, rules) -> int:
        col2 = round(115 * MM)
        for i, (a, b, c) in enumerate(rows):
            font = bold if i in bold_rows else sans
            draw.text((x0, y), a, font=font, fill=ink)
            draw.text((col2, y), b, font=font, fill=ink)
            draw.text((right - font.getlength(c), y), c, font=font, fill=ink)
            y += 62
            if i in rules:
                draw.line((x0, y + 4, right, y + 4), fill=110, width=3)
                y += 22
        return y

    # letterhead: a mark and the company name
    cx, cy, r = right - 70, round(22 * MM), 62
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=ink, width=14)
    draw.rectangle((cx - 12, cy - r - 30, cx + 12, cy + 4), fill=PAPER)
    draw.line((cx, cy - r - 10, cx, cy - 4), fill=ink, width=14)
    name = "Stadtwerke Lindenau"
    draw.text((right - 170 - head.getlength(name), cy - 48), name, font=head, fill=ink)

    if page == 1:
        draw.text(
            (x0, round(45 * MM)),
            "Stadtwerke Lindenau GmbH · Am Wasserturm 4 · 04179 Lindenau",
            font=sans_small,
            fill=90,
        )
        y = round(52 * MM)
        for row in ("Frau", "Erika Mustermann", "Kastanienallee 12", "04179 Lindenau"):
            draw.text((x0, y), row, font=sans, fill=ink)
            y += 56
        y = round(52 * MM)
        for label, value in (
            ("Kundennummer", "40 117 2083"),
            ("Vertragskonto", "2 0045 9918"),
            ("Datum", "18.11.2026"),
        ):
            draw.text((round(135 * MM), y), label, font=sans_small, fill=90)
            draw.text((round(135 * MM), y + 34), value, font=sans, fill=ink)
            y += 92

        y = round(100 * MM)
        draw.text((x0, y), "Ihre Jahresverbrauchsabrechnung 2026", font=bold, fill=ink)
        y = paragraphs(
            [
                "Sehr geehrte Frau Mustermann,",
                (
                    "mit diesem Schreiben erhalten Sie Ihre Abrechnung für Strom und "
                    "Wasser im Abrechnungszeitraum vom 01.11.2025 bis 31.10.2026. Ihr "
                    "Verbrauch lag in diesem Jahr 6 % unter dem des Vorjahres."
                ),
                (
                    "Aus Ihren geleisteten Abschlagszahlungen ergibt sich ein Guthaben, "
                    "das wir Ihnen in den nächsten Tagen auf das bekannte Konto "
                    "überweisen. Ihre neuen monatlichen Abschläge finden Sie auf Seite 2."
                ),
            ],
            y + 110,
        )
        table(
            [
                ("Leistung", "Verbrauch", "Betrag"),
                ("Strom (Grundversorgung)", "2.140 kWh", "712,45 €"),
                ("Wasser / Abwasser", "48 m³", "263,10 €"),
                ("Grundpreise", "12 Monate", "186,00 €"),
                ("Summe brutto", "", "1.161,55 €"),
                ("Geleistete Abschläge", "", "1.236,00 €"),
                ("Ihr Guthaben", "", "74,45 €"),
            ],
            y + 20,
            bold_rows=(0, 6),
            rules=(0, 3, 5),
        )
    else:
        draw.text((x0, round(45 * MM)), "Seite 2 von 2", font=sans_small, fill=90)
        y = round(60 * MM)
        draw.text((x0, y), "Ihre neuen Abschläge ab Dezember 2026", font=bold, fill=ink)
        y = table(
            [
                ("Fälligkeit", "Sparte", "Betrag"),
                ("monatlich zum 15.", "Strom", "58,00 €"),
                ("monatlich zum 15.", "Wasser", "22,00 €"),
                ("Abschlag gesamt", "", "80,00 €"),
            ],
            y + 110,
            bold_rows=(0, 3),
            rules=(0, 2),
        )
        y = paragraphs(
            [
                (
                    "Die Abschläge buchen wir wie bisher per SEPA-Lastschrift von "
                    "Ihrem Konto ab. Sie müssen nichts weiter tun."
                ),
                (
                    "Hinweis zu Ihrem Zählerstand: Wir haben den Zählerstand am "
                    "31.10.2026 selbst abgelesen. Weicht Ihr eigener Stand ab, "
                    "melden Sie sich bitte innerhalb von vier Wochen bei uns."
                ),
                (
                    "Fragen zu Ihrer Abrechnung beantworten wir gerne telefonisch "
                    "unter 0341 555 0100, Montag bis Freitag von 8 bis 18 Uhr."
                ),
            ],
            y + 90,
        )
        for row in ("Mit freundlichen Grüßen", "", "Ihre Stadtwerke Lindenau"):
            draw.text((x0, y + 40), row, font=sans, fill=ink)
            y += 58

    footer_y = height - round(22 * MM)
    draw.line((x0, footer_y - 30, right, footer_y - 30), fill=150, width=2)
    draw.text(
        (x0, footer_y),
        "Geschäftsführung: M. Beispiel · Amtsgericht Lindenau HRB 1234 · "
        "IBAN DE00 0000 0000 0000 0000 00",
        font=sans_small,
        fill=110,
    )
    _scanned(image).save(path, dpi=(300, 300))


RECEIPTS = [
    {
        "shop": "Baumarkt Holzweg",
        "address": ("Werkstattstraße 40", "04179 Lindenau", "www.holzweg.example"),
        "items": [
            ("Schrauben 4x40 200St", 1, 6.49),
            ("Dübel 6mm 100St", 1, 3.99),
            ("Holzleim D3 250g", 1, 5.29),
            ("Schleifpapier K120", 3, 1.19),
            ("Malerkrepp 30mm", 2, 2.79),
            ("Abdeckfolie 4x5m", 1, 2.49),
            ("Wandfarbe weiß 5L", 1, 24.95),
            ("Farbrolle 18cm", 1, 4.99),
            ("Abstreifgitter", 1, 1.99),
            ("Pinselset 3tlg", 1, 5.49),
            ("Spachtelmasse 1kg", 1, 6.79),
            ("Japanspachtel-Set", 1, 3.99),
            ("Arbeitshandschuhe", 1, 3.49),
            ("Kabelbinder 100St", 1, 2.99),
            ("Leuchtmittel LED E27", 4, 2.49),
            ("Verlängerung 5m", 1, 9.99),
            ("Cuttermesser", 1, 4.49),
            ("Ersatzklingen 10St", 1, 2.29),
            ("Wasserwaage 60cm", 1, 12.99),
            ("Zollstock 2m", 1, 4.99),
        ],
        "payment": "Girocard",
        "date": "22.11.2026",
        "time": "11:27",
        "bon": "88102",
        "till": "7",
        "footer": ("Umtausch innerhalb von 30 Tagen", "nur mit Kassenbon."),
    },
    {
        "shop": "Apotheke am Markt",
        "address": ("Markt 1", "04179 Lindenau"),
        "items": [
            ("Ibuprofen 400 20St", 1, 3.95),
            ("Nasenspray", 1, 4.20),
        ],
        "payment": "Girocard",
        "date": "30.11.2026",
        "time": "09:51",
        "bon": "5520",
        "till": "1",
    },
    {
        "shop": "Bäckerei Sonnenkorn",
        "address": ("Lindenstraße 8", "04179 Lindenau", "Tel. 0341 555 0182"),
        "items": [
            ("Dinkelvollkornbrot", 1, 4.60),
            ("Laugenbrezel", 3, 0.95),
            ("Franzbrötchen", 2, 2.10),
            ("Milchkaffee groß", 1, 3.80),
        ],
        "payment": "Bar",
        "date": "28.11.2026",
        "time": "08:14",
        "bon": "4471",
        "till": "1",
    },
    {
        "shop": "Markthalle Nord",
        "address": ("Frischemarkt & Feinkost", "Hafenweg 21", "04179 Lindenau"),
        "items": [
            ("Äpfel Elstar 1kg", 1, 2.99),
            ("Bio Vollmilch 1L", 2, 1.39),
            ("Bergkäse 250g", 1, 4.49),
            ("Haferflocken zart", 1, 1.19),
            ("Tomaten Rispe", 1, 2.79),
            ("Olivenöl nativ 0,5L", 1, 7.99),
            ("Basmatireis 1kg", 1, 2.89),
            ("Mineralwasser 6x1,5", 1, 3.54),
            ("Pfand", 6, 0.25),
            ("Bananen", 1, 1.65),
            ("Joghurt Natur 500g", 2, 1.09),
            ("Schokolade Zartbitter", 2, 1.49),
        ],
        "payment": "Girocard",
        "date": "29.11.2026",
        "time": "17:42",
        "bon": "20931",
        "till": "4",
        "footer": ("Wir sind Mo–Sa von 7 bis 21 Uhr", "für Sie da."),
    },
    {
        "shop": "Café Ahorn",
        "address": ("Am Rosenplatz 3", "04179 Lindenau"),
        "items": [
            ("Cappuccino", 2, 3.40),
            ("Käsekuchen", 1, 3.90),
            ("Apfelschorle 0,4", 1, 3.20),
        ],
        "payment": "Visa",
        "date": "01.12.2026",
        "time": "15:06",
        "bon": "318",
        "till": "2",
    },
]


# -- inner process: drive the real app -----------------------------------------
def run_inner(args: argparse.Namespace) -> int:
    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    gi.require_version("Gsk", "4.0")
    gi.require_version("Graphene", "1.0")
    from gi.repository import Adw, GLib, Graphene, Gsk, Gtk

    import sheaf.app as app_module
    import sheaf.upload.dialog as dialog_module
    import sheaf.window as window_module
    from sheaf.device import DeviceLookup
    from sheaf.scan import ScanJob
    from sheaf.status import classify
    from sheaf.upload.base import ConnectionInfo, TaskOutcome, TaskState

    out = (ROOT / args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="sheaf-demo-"))
    rng = random.Random(208)

    letter = [work / "letter-1.png", work / "letter-2.png"]
    for n, path in enumerate(letter, start=1):
        _letter(path, n)
    receipts = []
    for i, spec in enumerate(RECEIPTS):
        path = work / f"receipt-{i}.png"
        _receipt(spec, rng, path)
        receipts.append(path)

    # -- fakes -------------------------------------------------------------
    next_batch: list[Path] = []

    class DemoScanJob(ScanJob):
        """Hands over the next demo pages instead of running scanimage."""

        def start(self) -> None:
            batch = list(next_batch)
            next_batch.clear()

            def run() -> None:
                for n, source in enumerate(batch, start=1):
                    for step in range(1, 5):
                        self._on_progress(step / 4)
                        time.sleep(0.02)
                    target = self.tmpdir / f"page-{n:04d}.png"
                    shutil.copyfile(source, target)
                    self._on_page(target)
                self._on_finished(classify(0, len(batch)))

            threading.Thread(target=run, daemon=True).start()

    class FakeTokenStore:
        def __init__(self, *_a, **_k) -> None: ...

        @property
        def uses_keyring(self) -> bool:
            return True

        def storage_note(self) -> str:
            return "Stored in your keyring (Secret Service)"

        def get(self, _account: str) -> str:
            return "0f3c9a51d2e84b7aa6c1e5f90b2d47c8e1a3f6b9"

        def set(self, *_a) -> None: ...

        def delete(self, *_a) -> None: ...

    #: task id -> what polling it reports, in submission order
    scripted = [
        TaskState(TaskOutcome.SUCCESS, document_id=412),
        TaskState(TaskOutcome.SUCCESS, document_id=413),
        TaskState(TaskOutcome.PENDING),
        TaskState(
            TaskOutcome.FAILURE,
            message="Not consuming receipt.pdf: It is a duplicate of "
            "Markthalle Nord 2026-11-29 (#413).",
        ),
    ]

    class FakeUploader:
        def __init__(self) -> None:
            self._count = 0

        def test_connection(self) -> ConnectionInfo:
            return ConnectionInfo(True, "Connected to Paperless-ngx 2.19", "2.19")

        def upload(self, _pdf, _meta) -> str:
            time.sleep(0.05)
            self._count += 1
            return str(self._count - 1)

        def poll(self, task_id: str) -> TaskState:
            return scripted[int(task_id)]

        def list_tags(self, *, refresh: bool = False):
            return []

        list_correspondents = list_document_types = list_tags

    window_module.ScanJob = DemoScanJob
    window_module.find_device = lambda: DeviceLookup("canon_dr:libusb:001:014")
    app_module.TokenStore = FakeTokenStore
    dialog_module.TokenStore = FakeTokenStore
    app_module.make_uploader = lambda *_a, **_k: FakeUploader()

    # A first-run config at the screenshot size, with Paperless set up.
    from sheaf.config import Config

    config = Config.first_run()
    config.window.width, config.window.height = WINDOW_SIZE
    config.window.maximized = False
    config.paperless.base_url = "https://paperless.example.com"
    config.save()

    settings = Gtk.Settings.get_default()
    settings.set_property("gtk-font-name", "Adwaita Sans 11")
    settings.set_property("gtk-icon-theme-name", "Adwaita")
    # Animations run on the frame clock, which broadway barely ticks with no
    # browser attached; a dialog would be captured mid-way through opening.
    settings.set_property("gtk-enable-animations", False)
    style = Adw.StyleManager.get_default()

    app = app_module.SheafApplication()
    app.register(None)
    app.activate()
    win = app._window
    assert win is not None
    # Broadway's virtual monitor is 1024x768 with no browser attached; a size
    # request is what makes the window larger than that.
    win.set_size_request(*WINDOW_SIZE)
    # Toasts would sit over the action bar in every shot.
    win.toast = lambda _message: None
    queue = app.upload_queue
    context = GLib.MainContext.default()

    def pump(seconds: float = 0.0, until=None, timeout: float = 20.0) -> None:
        deadline = time.monotonic() + (seconds if until is None else timeout)
        while time.monotonic() < deadline:
            while context.pending():
                context.iteration(False)
            if until is not None and until():
                break
            time.sleep(0.01)
        # one more round so the last change is laid out and drawn
        for _ in range(3):
            while context.pending():
                context.iteration(False)
            time.sleep(0.03)

    def all_cards_loaded() -> bool:
        return all(
            card.holder.get_visible_child_name() == "image"
            for card in win._cards.values()
        )

    def select_preset(name: str) -> None:
        model = win._sidebar.preset_row.get_model()
        for i in range(model.get_n_items()):
            if model.get_string(i) == name:
                win._sidebar.preset_row.set_selected(i)
                return
        raise KeyError(name)

    def scan(pages: list[Path], preset: str) -> None:
        select_preset(preset)
        next_batch[:] = pages
        win._start_scan()
        pump(until=lambda: win._job is None and all_cards_loaded())

    def wait_queue(*states: str) -> None:
        """Until the queue's items have reached exactly these states."""

        def ready() -> bool:
            return tuple(it.state.value for it in queue.items()) == states

        pump(until=ready, timeout=60)
        if not ready():
            raise SystemExit(f"queue stuck at {[it.state for it in queue.items()]}")

    # -- rendering ------------------------------------------------------------
    renderer = Gsk.CairoRenderer()
    renderer.realize_for_display(win.get_display())
    # Never let it be freed: GSK aborts on disposing a realized renderer, and
    # the process leaves through os._exit (see main) without unrealizing.
    _KEEP_ALIVE.append(renderer)

    def painted(widget: Gtk.Widget, frames: int = 2) -> None:
        """Wait for ``frames`` real paints of the widget's surface.

        WidgetPaintable reuses the render nodes from the last frame actually
        painted, and broadway paints only about once a second with no
        browser attached, so anything changed since then (an open dialog,
        a reparented widget) would be missing from the shot.
        """
        clock = widget.get_frame_clock()
        count = [0]
        handler = clock.connect(
            "after-paint", lambda *_: count.__setitem__(0, count[0] + 1)
        )
        widget.queue_draw()
        pump(until=lambda: count[0] >= frames, timeout=10)
        clock.disconnect(handler)

    def render(widget: Gtk.Widget, path: Path) -> None:
        painted(widget)
        w, h = widget.get_width(), widget.get_height()
        paintable = Gtk.WidgetPaintable.new(widget)
        snapshot = Gtk.Snapshot()
        snapshot.scale(args.scale, args.scale)
        paintable.snapshot(snapshot, w, h)
        node = snapshot.to_node()
        if node is None:
            raise RuntimeError(f"{widget} rendered nothing for {path.name}")
        rect = Graphene.Rect().init(0, 0, w * args.scale, h * args.scale)
        texture = renderer.render_texture(node, rect)
        texture.save_to_png(str(path))
        _optimise(path)
        print(f"wrote {path} ({w}x{h} @{args.scale}x)")

    # -- the session ------------------------------------------------------------
    style.set_color_scheme(Adw.ColorScheme.FORCE_LIGHT)
    pump(until=lambda: win._device is not None)

    # Earlier in the session: a two-page letter and two receipts, already
    # filed in Paperless, one still being consumed, two not sent yet — and
    # the receipt that just came out of the feeder, selected.
    scan(letter, "A4 document")
    win._send_to_paperless()  # → #412
    scan([receipts[3]], "Receipt (auto-size)")
    win._send_to_paperless()  # → #413
    scan([receipts[2]], "Receipt (auto-size)")
    win._send_to_paperless()  # stays consuming
    wait_queue("done", "done", "consuming")
    scan([receipts[0]], "Receipt (auto-size)")
    scan([receipts[1]], "Receipt (auto-size)")
    scan([receipts[4]], "Receipt (auto-size)")
    win._sidebar_button.grab_focus()
    pump(0.5)

    shots = args.only.split(",") if args.only else None

    def wanted(name: str) -> bool:
        return shots is None or name in shots

    if wanted("main"):
        render(win, out / "main.png")
    if wanted("main-dark"):
        style.set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        render(win, out / "main-dark.png")
        style.set_color_scheme(Adw.ColorScheme.FORCE_LIGHT)

    if wanted("preview"):
        page = win._pages[2]  # the supermarket receipt
        from sheaf.preview import PagePreview

        preview = PagePreview(page, parent=win, on_crop_changed=lambda _p: None)
        preview.set_default_size(900, 820)
        preview.present()
        pump(until=lambda: preview._decoded is not None)
        preview._set_stop(preview._fit_stop() + 3)
        pump(0.5)
        render(preview, out / "preview.png")
        preview.set_visible(False)

    if wanted("upload-queue"):
        # Resend the supermarket receipt: Paperless rejects it as a duplicate.
        resend = [win._pages[2]]
        queue.submit(name=window_module._queue_item_label(resend), pages=resend)
        wait_queue("done", "done", "consuming", "failed")
        base = out / "upload-queue.png"
        render(win, base)
        # Rendering anything inside a popover's own surface aborts under
        # broadway, so the popover's content is moved into a plain toplevel
        # with the popover background, rendered there, and given the
        # popover chrome (card, border, shadow, arrow) when composited.
        popover = win._queue_button.get_popover()
        content = popover.get_child()
        popover.set_child(None)
        # The footer's Retry all / Clear finished buttons render blank once
        # moved out of the popover (unresolved), so the shot shows the list.
        content.get_last_child().set_visible(False)
        css = Gtk.CssProvider()
        css.load_from_string(
            "window.popover-shot { background: var(--popover-bg-color); }"
        )
        Gtk.StyleContext.add_provider_for_display(
            win.get_display(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        holder = Gtk.Window(
            decorated=False, child=content, css_classes=["popover-shot"]
        )
        holder.present()
        pump(0.6)
        content_path = work / "popover-content.png"
        render(holder, content_path)
        holder.set_visible(False)
        _composite_popover(base, content_path, win, win._queue_button, args.scale)

    if wanted("paperless-settings"):
        win.open_paperless_settings()
        pump(0.3)
        # Scroll to the bottom, so the upload compression group is in view.
        scroller = _find(win.get_visible_dialog(), Gtk.ScrolledWindow)
        painted(win)
        adjustment = scroller.get_vadjustment()
        adjustment.set_value(adjustment.get_upper() - adjustment.get_page_size())
        render(win, out / "paperless-settings.png")

    shutil.rmtree(work, ignore_errors=True)
    return 0


def _optimise(path: Path) -> None:
    """Quantise to 256 colours, without dithering. The UI is nearly all
    greys and one accent, so this is visually lossless at a third of the
    size — about 300 KB for a 2880x1800 shot."""
    from PIL import Image

    image = Image.open(path)
    image.load()
    method = (
        Image.Quantize.FASTOCTREE if image.mode == "RGBA" else Image.Quantize.MEDIANCUT
    )
    image.quantize(256, method=method, dither=Image.Dither.NONE).save(
        path, optimize=True
    )


def _find(widget, kind):
    """The first descendant of ``widget`` (depth first) that is a ``kind``."""
    child = widget.get_first_child()
    while child is not None:
        if isinstance(child, kind):
            return child
        found = _find(child, kind)
        if found is not None:
            return found
        child = child.get_next_sibling()
    return None


def _composite_popover(base: Path, content: Path, win, button, scale: float) -> None:
    """Paste a popover's rendered content under ``button``, wrapped in
    popover chrome: centred under the button, kept inside the window."""
    from PIL import Image, ImageDraw, ImageFilter

    image = Image.open(base).convert("RGBA")
    body = Image.open(content).convert("RGBA")
    pad, radius, arrow = 0, round(12 * scale), round(8 * scale)
    width, height = body.width + 2 * pad, body.height + 2 * pad

    _ok, bounds = button.compute_bounds(win)
    anchor_x = (bounds.get_x() + bounds.get_width() / 2) * scale
    top = (bounds.get_y() + bounds.get_height()) * scale + arrow + round(2 * scale)
    margin = round(6 * scale)
    left = min(max(anchor_x - width / 2, margin), image.width - width - margin)
    left, top = round(left), round(top)

    # soft shadow
    shadow = Image.new("RGBA", image.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        (left, top + scale, left + width, top + height + 2 * scale),
        radius,
        fill=(0, 0, 0, 70),
    )
    image.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(6 * scale)))

    # card + arrow, filled with the popover background the content was
    # rendered against (its top-left pixel), outlined like Adwaita's border
    fill = body.getpixel((0, 0))
    fill = fill if fill[3] else (255, 255, 255, 255)
    chrome = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(chrome)
    outline = (0, 0, 0, 36)
    draw.rounded_rectangle(
        (left, top, left + width, top + height),
        radius,
        fill=fill,
        outline=outline,
        width=max(1, round(scale / 2)),
    )
    ax = round(anchor_x)
    draw.polygon(
        [(ax - arrow, top + 1), (ax, top - arrow), (ax + arrow, top + 1)], fill=fill
    )
    draw.line(
        [(ax - arrow, top), (ax, top - arrow), (ax + arrow, top)],
        fill=outline,
        width=max(1, round(scale / 2)),
    )
    image.alpha_composite(chrome)
    image.alpha_composite(body, (left + pad, top + pad))
    image.convert("RGB").save(base)
    _optimise(base)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default="docs/screenshots")
    parser.add_argument("--scale", type=float, default=2.0)
    parser.add_argument("--only", help="comma-separated shot names")
    args = parser.parse_args()
    if os.environ.get(CHILD_FLAG):
        # Leave with os._exit either way: normal interpreter teardown would
        # finalise the realized GSK renderer, which GSK answers with an
        # assertion abort.
        try:
            status = run_inner(args)
        except BaseException:  # report anything, then leave via os._exit
            import traceback

            traceback.print_exc()
            status = 1
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(status)
    return run_outer(args)


if __name__ == "__main__":
    raise SystemExit(main())
