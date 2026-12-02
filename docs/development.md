# Development

## Running from a checkout

Everything except a few Python packages comes from the system. On Arch:

```sh
sudo pacman -S sane gtk4 libadwaita python-gobject uv
git clone https://github.com/nicojeske/sheaf.git
cd sheaf
./run.sh
```

`run.sh` does three things:

- creates `.venv` **with `--system-site-packages`**, because PyGObject cannot be
  installed reliably from PyPI, so `gi`, GTK4 and libadwaita are inherited from
  the system
- installs the project into the venv in editable mode
- launches the app

A plain `uv run` will **not** work, because it builds an isolated venv with no
`gi`.

### Without a venv

Every dependency is packaged on Arch, so you can skip the venv entirely:

```sh
sudo pacman -S sane gtk4 libadwaita python-gobject img2pdf python-keyring \
    python-requests python-pillow python-tomli-w
PYTHONPATH=src python3 -m sheaf
```

When run from a checkout, the app adds `data/icons` to the icon theme search
path, so the window and About dialog show the real icon without installing it.

### Desktop entry for a checkout

The shipped desktop file runs `sheaf`, so put a `sheaf` on your `PATH` that
points at `run.sh`, then install the entry and icon:

```sh
ln -s "$PWD/run.sh" ~/.local/bin/sheaf
install -Dm644 data/dev.njeske.Sheaf.desktop -t ~/.local/share/applications/
install -Dm644 data/icons/hicolor/scalable/apps/dev.njeske.Sheaf.svg \
    -t ~/.local/share/icons/hicolor/scalable/apps/
```

## Tests

```sh
.venv/bin/python -m pytest        # 132 tests, no GTK involved
```

CI runs the same suite with `uv sync && uv run pytest`. That works because no
test imports `gi`.

The pure logic is deliberately free of any `gi` import so it can be tested:

| Module | What it covers |
|---|---|
| `argv.py` | option ordering |
| `geometry.py` | the fixed-point grid |
| `status.py` | exit codes |
| `imaging.py` | crop detection and padding |
| `export.py` | page assembly and upload compression |
| `upload/paperless.py` | request building |
| `upload/queue.py` | the background upload state machine |

The upload queue is driven deterministically through its `tick()` method
against a fake uploader and clock, so the test suite has no real threads and no
waiting. There are no GTK integration tests.

The split that makes that possible matters when adding to the image side:

- `imaging.py` is pure Pillow.
- `thumbnails.py` is the GTK layer that runs it on a worker thread and turns the
  result into a texture.
- `preview.py` owns the zoomable page window.

See [`NOTES.md`](../NOTES.md) for the device behaviour that was tested,
including several points where reality differs from the documentation.

## Screenshots

```sh
.venv/bin/python tools/screenshots.py
```

This regenerates everything in `docs/screenshots/`. The app runs headless in a
private `gtk4-broadwayd` display, with made-up receipts, a fake scanner and a
scripted fake Paperless. It never touches your config, keyring, scanner or
network. The output is stock Adwaita whatever your desktop's theme is.

Rerun it after any visible UI change. The AppStream metainfo links to these
files on `main`.

## Releasing

Releases are built entirely by GitHub Actions (`.github/workflows/release.yml`)
from a version tag:

1. Bump `__version__` in `src/sheaf/__init__.py`. It is the only place the
   version lives: `pyproject.toml` and the About dialog read it from there.
2. Add a `<release version="X.Y.Z" date="YYYY-MM-DD">` entry at the top of
   `<releases>` in `data/dev.njeske.Sheaf.metainfo.xml`.
3. Commit, then tag and push:

   ```sh
   git tag vX.Y.Z
   git push origin main vX.Y.Z
   ```

The workflow fails early if the tag, `__version__` and the metainfo disagree.
Then it runs the tests and builds:

| Asset | What it is |
|---|---|
| `sheaf-X.Y.Z.tar.gz`, `sheaf-X.Y.Z-py3-none-any.whl` | sdist and wheel |
| `sheaf-x86_64.AppImage`, `.zsync` | AppImage with everything bundled, and its delta-update file |
| `sheaf-x86_64.flatpak` | Flatpak bundle on the GNOME runtime, with SANE's `canon_dr` backend built in |
| `PKGBUILD` | Arch package recipe pinned to this release's sdist and its sha256 |
| `SHA256SUMS` | checksums of all of the above |

It then creates the GitHub release with generated notes. The AppImage, the
Flatpak and the PKGBUILD have unversioned names, so
`releases/latest/download/<name>` always points at the newest one.

### AppImage

The AppImage is made with
[quick-sharun](https://github.com/pkgforge-dev/Anylinux-AppImages) from the
Arch package that the `pkgbuild` job has just built. It bundles everything,
glibc included, so it runs on any distro. The recipe is
`packaging/appimage/make-appimage.sh`. It contains three Sheaf-specific
details:

- **SANE's config path.** libsane reads its configuration from the compiled-in
  `/etc/sane.d`, which `PATH_MAPPING` points into the AppImage. That bundled
  config contains a `dll.conf` listing only `canon_dr`, plus the backend's own
  `canon_dr.conf` with the USB ids it probes.
- **Compiled Python modules.** Pillow's, pikepdf's and lxml's compiled modules
  are listed explicitly. quick-sharun finds libraries by tracing a short run
  of the app, and pikepdf is only imported when exporting, so its `libqpdf`
  would otherwise be left out.
- **Fixed file names.** The output is renamed to `sheaf-x86_64.AppImage`, and
  its `.zsync` is regenerated to match, which is what self-updates fetch.

To build it locally (needs Docker; the build replaces system packages, so it
runs in a container):

```sh
packaging/appimage/build-local.sh     # → dist/sheaf-x86_64.AppImage
```

Run any bundled binary through the AppImage to check it, for example
`dist/sheaf-x86_64.AppImage scanimage -L`.

### Flatpak

The manifest is `flatpak/dev.njeske.Sheaf.yml`. It builds on the GNOME 51
runtime (Python 3.14) and adds two things:

- **SANE**, built from the upstream `sane-backends` release with only the
  `canon_dr` backend.
- **Sheaf's Python dependencies**, as pinned binary wheels.

The wheels are locked in two steps, both of which are committed:

1. `flatpak/requirements.txt` locks the dependencies for the runtime's Python.
2. `flatpak/python3-requirements.json` is the Flatpak module that installs
   those exact wheels by URL and sha256.

Regenerate both when the dependencies in `pyproject.toml` change, or when the
runtime moves to a new Python:

```sh
uv pip compile pyproject.toml --python-version 3.14 \
    --python-platform x86_64-manylinux_2_28 --no-annotate -o flatpak/requirements.txt
uvx req2flatpak -r flatpak/requirements.txt -t 314-x86_64 \
    -o flatpak/python3-requirements.json
```

To build and install locally, you need `org.flatpak.Builder` and
`org.gnome.Sdk//51` from Flathub:

```sh
flatpak run org.flatpak.Builder --user --install --force-clean \
    build-dir flatpak/dev.njeske.Sheaf.yml
```
