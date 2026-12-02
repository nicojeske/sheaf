<div align="center">

<img src="data/icons/hicolor/scalable/apps/dev.njeske.Sheaf.svg" width="112" alt="">

# Sheaf

**Scan receipts and documents on a Canon imageFORMULA P-208II, straight into
[Paperless-ngx](https://docs.paperless-ngx.com/).**

[![CI](https://github.com/nicojeske/sheaf/actions/workflows/ci.yml/badge.svg)](https://github.com/nicojeske/sheaf/actions/workflows/ci.yml)
[![Latest release](https://img.shields.io/github/v/release/nicojeske/sheaf?sort=semver)](https://github.com/nicojeske/sheaf/releases/latest)
[![License: MIT](https://img.shields.io/github/license/nicojeske/sheaf)](LICENSE)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/main-dark.png">
  <img src="docs/screenshots/main.png" alt="Sheaf with a scanned letter and six receipts, each cropped to its content and labelled with its real size; two are already uploaded to Paperless">
</picture>

</div>

*sheaf* (n.): a bundle of sheets held together; what you put in the feeder.

## Why

Receipts come in every length, and a sheet-fed scanner does not know how long
the one in its feeder is. The P-208II's SANE driver can solve that itself:
`swcrop` trims the empty strip and `swdeskew` straightens what is left. NAPS2
cannot reach either option, because its SANE driver silently drops
`Bool`-typed backend options.

Sheaf exists to use them. It scans the full strip, lets the driver crop and
straighten it, then adds back a clean margin, so a 12 cm till receipt comes out
as a 12 cm page, ready for Paperless.

## Features

- **Auto-sized receipts.** The full 355 mm strip goes in and a page the size of
  the receipt comes out, deskewed and despeckled in the driver.
- **Crop to content, with a margin.** Dust-proof content detection pads the
  driver's tight crop back to a readable 4 mm. It is stored as metadata, so the
  original scan is never rewritten.
- **Live pages.** Thumbnails appear while the batch is still feeding. Rotate,
  reorder, delete, or zoom in to 100% to check a total.
- **One-click Paperless upload, in the background.** Press Send and feed the
  next receipt: uploads and consumption run in a queue that shows the real
  outcome, including "duplicate of #413", with a one-click retry.
- **Small uploads.** Paperless PDFs are JPEG-compressed to about 0.5 MB a page
  by default. Save as PDF stays lossless.
- **Nothing hidden.** Every control is a `scanimage` option, and the exact
  command is always one click away to copy.
- **Recovers a stuck scanner.** A wedged device is reset over USB, with no root
  and no replugging, and the scan is retried.
- **Up to 1000 mm in one pass** on a P-208II running
  [patched firmware](docs/device-limits.md). Stock firmware stops at 355 mm.

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/upload-queue.png" alt="The upload queue: two documents consumed, one being consumed, one rejected as a duplicate with a retry button"></td>
    <td width="50%"><img src="docs/screenshots/paperless-settings.png" alt="Paperless settings with server, token, defaults and upload compression"></td>
  </tr>
  <tr>
    <td align="center">Background upload queue</td>
    <td align="center">Paperless settings and upload compression</td>
  </tr>
</table>

<p align="center">
  <img src="docs/screenshots/preview.png" width="62%" alt="The page preview zoomed into a supermarket receipt">
  <br>Preview at scan resolution, with the crop toggle
</p>

## Install

Sheaf is for Linux and supports **exactly one scanner, the Canon
imageFORMULA P-208II**, via SANE's `canon_dr` backend. That is deliberate:
every option and limit in the app was measured on that device.

### AppImage

One file with everything inside, SANE included. It runs on any distro:

```sh
curl -LO https://github.com/nicojeske/sheaf/releases/latest/download/sheaf-x86_64.AppImage
chmod +x sheaf-x86_64.AppImage
./sheaf-x86_64.AppImage
```

It can update itself in place with
[AppImageUpdate](https://github.com/AppImageCommunity/AppImageUpdate) or a
manager such as Gear Lever.

### Flatpak

The bundle has everything built in, including SANE, and fetches the GNOME
runtime from Flathub on install:

```sh
curl -LO https://github.com/nicojeske/sheaf/releases/latest/download/sheaf-x86_64.flatpak
flatpak install --user sheaf-x86_64.flatpak
```

### Arch Linux

Every dependency is in the official repositories. Build the package from the
release's PKGBUILD:

```sh
mkdir sheaf && cd sheaf
curl -LO https://github.com/nicojeske/sheaf/releases/latest/download/PKGBUILD
makepkg -si
```

### From source

```sh
sudo pacman -S sane gtk4 libadwaita python-gobject uv   # or your distro's equivalents
git clone https://github.com/nicojeske/sheaf.git
cd sheaf && ./run.sh
```

See [development](docs/development.md) for why this needs a venv with system
site packages.

The AppImage and the Flatpak bring their own SANE. Your system still needs
access to the scanner's USB device; if your distro does not have the `sane`
package installed, see [Troubleshooting](docs/troubleshooting.md#permissions).

## Quick start

1. Plug in the P-208II. The header says **CANON P-208II ready**.
2. Pick a preset. **Receipt (auto-size)** is the default.
3. Load the feeder and press **Scan**. Pages appear as they come out, already
   selected.
4. Press **Send to Paperless** and feed the next one. Set up the server once
   under **☰ → Paperless settings…**.

## Documentation

- [Using Sheaf](docs/usage.md): presets, the two crops, pages, selection,
  configuration
- [Paperless-ngx](docs/paperless.md): setup, the upload queue, compression,
  retries
- [Device limits](docs/device-limits.md): what the P-208II can and cannot do,
  and the 1000 mm firmware patch
- [Troubleshooting](docs/troubleshooting.md): permissions, error messages, a
  scanner that "disappears"
- [Development](docs/development.md): running from source, tests, screenshots,
  releases
- [`NOTES.md`](NOTES.md): the lab notebook behind all of it

## License

[MIT](LICENSE)
