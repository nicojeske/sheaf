# Using Sheaf

The sidebar mirrors the backend's own option groups (Standard, Geometry,
Enhancement, Advanced), so every control maps one-to-one onto a `scanimage`
option. The **scanimage command** expander at the bottom always shows the exact
command that will run.

**After scanning** is the one group that is not a backend group. It holds the
app's own post-processing, which is why those controls do not appear in the
echoed command.

## Presets

| Preset | Page | Scan area | Mode | DPI | Driver options | After scanning |
|---|---|---|---|---|---|---|
| **Receipt (auto-size)** | 216 × 355.6 mm | full page | Gray | 300 | swcrop, swdeskew, swdespeck 2, swskip 2 | crop, 4 mm margin |
| Receipt (80 mm window) | 80 × 355.6 mm | full page | Gray | 300 | same | same |
| A4 document | 210 × 297 mm | full page | Gray | 300 | swdeskew | — |
| A4 duplex | 210 × 297 mm | full page | Gray | 300 | swdeskew, ADF Duplex | — |

**Receipt (auto-size)** is the default on first run. It scans the full 35.5 cm
strip and lets `swcrop` trim it down, so a 12 cm till receipt comes out as a
12 cm page instead of 35 cm of whitespace. Tested on a real receipt: 355.6 mm
in, 308.9 mm out. `swcrop` and `swdeskew` buffer the whole page in the driver,
so these scans are noticeably slower. That is the trade-off.

It scans the **full 216 mm width** on purpose. `--page-width` centres the scan
window in the paper path, so a narrow 80 mm window is an aperture in the middle
of it. A till roll fed a few millimetres off centre then loses an edge: on the
first real test, that cost the first character of every line. Scanning full
width and letting `swcrop` find the edges avoids that entirely. **Receipt
(80 mm window)** keeps the narrow behaviour for smaller, faster scans, if you
trust how the paper feeds.

Use **Save as preset…** to store your own presets. They are saved and appear in
the same list.

## Cropping, and why there are two crops

`swcrop` trims to the ink boundary and stops. It leaves **no margin at all**: on
the first real receipt the text ran to the very first pixel column. That looks
wrong on paper and gives OCR nothing to work with.

So **Crop to content with a margin** (under *After scanning*) crops again in the
app, where the box can be padded. It finds the content itself and keeps the
margin you set, 4 mm by default. When the scan has no whitespace left to keep,
which is exactly what `swcrop` hands over, the margin is *added*, padded with
the paper colour sampled from the page so the seam is invisible.

Detection ignores dust. Taking the bounding box of dark pixels would fail: one
speck at the edge of the sheet would give back the full 216 mm width. Instead,
the page is reduced to a grid of one-millimetre blocks, and only connected
patches of several blocks count as content. It errs outwards by up to a
millimetre, which is the right direction. A crop a hair too generous is
invisible; one a hair too tight shaves the digit off a total.

The two crops work together, and the app's own crop is the one to reach for.
`swcrop` still earns its place because it deskews and crops together in the
driver, so leave both on for receipts. If you want the app to do all of it,
turn `swcrop` off and raise the margin.

Each card shows what the page actually came out as (`78 × 309 mm`, not
`216 × 356 mm`), so a crop that went wrong is visible without exporting
anything. The crop is metadata: the scanned PNG is never rewritten, so the
**Crop to content** button in the preview window can switch it off and back on
freely.

## Pages

Scanned pages appear as thumbnails while the batch is still running. You can
rotate, preview, reorder or delete each page. Rotation and cropping are metadata
only: the scanned PNG is never rewritten. Both cost nothing, can be undone, and
are applied once, at export time.

Every card is the same size whatever shape the page is, and the thumbnail is
drawn inside it at its own aspect ratio. An A4 page nearly fills the box; a till
roll is a narrow strip down the middle. The caption underneath gives the page's
real size in millimetres.

**Preview** opens the page at the resolution it was scanned at, with zoom
(buttons, or <kbd>Ctrl</kbd>+scroll) and *Fit to window*. Fit on a 355 mm strip
leaves the text unreadably small, so zooming in is the point. 100% means one
scan pixel per screen pixel.

### Selection

Every page from the scan run in progress is selected automatically as it
arrives, so a freshly scanned receipt is ready to send the moment it finishes.
There is no need to click it first.

Click a card's thumbnail to add it to the selection or take it out. This is
deliberately a plain click rather than a modifier, because Ctrl+click does not
register reliably on every system. The rotate/move/delete/preview buttons
underneath are unaffected.

Starting a new scan clears the previous selection instead of adding to it, so
two receipts scanned back to back stay separate documents even before either is
sent.

Selecting nothing means "all pages" for **Save as PDF** and **Save as images**.
For **Send to Paperless** it means "every page not already queued or uploaded",
so pages already sent are not silently swept up again.

## Configuration

`${XDG_CONFIG_HOME:-~/.config}/scanner/config.toml` holds window state,
last-used settings, your presets, and the Paperless URL and defaults. The
directory is still `scanner/` rather than `sheaf/`, and the keyring entry is
still `scanner-paperless`. Renaming them when the app was renamed would have
orphaned existing configs and tokens for no visible gain.

The AppImage uses the same file and the same keyring entry as a native
install. The Flatpak keeps its own copy under
`~/.var/app/dev.njeske.Sheaf/config/scanner/`.

Two things are deliberately **not** stored there:

- **The API token.** It lives in the keyring; see [Paperless-ngx](paperless.md).
- **The scanner's device string.** `canon_dr:libusb:001:022` encodes a USB bus
  address that changes on replug and reboot, so it is looked up again at every
  launch.
