# Device limits worth knowing

All of these were measured on a real P-208II. [`NOTES.md`](../NOTES.md) has the
full detail, including several places where the device does not behave as its
documentation says.

- **This scanner does 1000 mm in a single pass, after a firmware patch.**
  - Stock P-208II firmware enforces a 355.5 mm ceiling in hardware. The
    `canon_dr` backend has no long document mode. Asking for a longer window
    gets a firmware-level rejection (`ASC 0x26`, invalid field) past roughly
    370–375 mm.
  - Reverse engineering Canon's own published firmware (`NOTES.md` §13) found
    the single byte that gates it. No host command can write that byte: the
    only code that does is unreachable.
  - The fix was to patch the code that *reads* the byte instead: a 4-byte
    change that makes the flag always read as enabled. It was flashed with
    Canon's own updater (the firmware carries no signature).
  - Tested on the device: `max length` went from 16800 (355.554 mm) to 47244
    (999.869 mm), and a 500 mm scan that previously failed now returns a true
    500 mm image. Stock SANE, no backend changes.
- **On a stock, unpatched P-208II the 355.5 mm ceiling still applies**, and
  pushing it does not fail cleanly. The first over-length scan reports success
  but returns a truncated image, while the receipt sits stuck in the transport.
  Only the *next* attempt reports the jam. Flip-and-stitch (`NOTES.md` §12) is
  the way to scan longer documents there, and on a patched device for anything
  over 1000 mm.
- **The receipt presets still scan a 355.5 mm strip, deliberately.** The
  scanner fills whatever window it is given, however short the paper. Using the
  full 1000 mm for every receipt would just make routine scans slower and
  larger. Raise **Page height** by hand for a genuinely long document.
- **ADF Duplex produces two images per sheet**, front then back. Pages are
  labelled "Sheet 3 (back)" accordingly.
- **Threshold only applies in Lineart mode.** The control is disabled otherwise
  and the option is not sent.
- **Brightness and contrast do nothing.** The backend advertises both as active
  and even builds a lookup table from them, but the image does not change:
  `--brightness -100` and `+100` produce histograms two levels apart. They are
  still in the sidebar because they are still in `scanimage --help`; do not
  expect them to work. See `NOTES.md` §11.
- **Colour mode fringes.** The sensor's three colour rows land about half a row
  either side of each other. Every text stroke gets a red edge on one side and a
  cyan edge on the other, so grey ink on white paper looks garishly
  oversaturated. **Use Gray unless the original really is coloured**; all four
  presets do. The offset is smaller than a pixel, so shifting channels cannot
  correct it.
- **Highlights clip at 240** in every channel, with nothing at 239. Paper comes
  out a flat 240, which is fine, but anything paler than the clip point is
  flattened and cannot be recovered afterwards.
- **There is no flatbed and no "ADF Back" source**, and only seven resolutions
  (100/150/200/240/300/400/600). That is what the firmware reports.
