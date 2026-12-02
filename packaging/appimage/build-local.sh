#!/usr/bin/env bash
# Build the AppImage locally, the way the release workflow does, in an
# unprivileged Docker container. Writes dist/sheaf-x86_64.AppImage.
#
#   packaging/appimage/build-local.sh
#
# Needs docker and uv. The container replaces system packages with
# debloated ones, which is why this does not run on the host.
set -euo pipefail
cd "$(dirname "$0")/../.."

# The same commit of the setup action that release.yml pins.
SETUP_ACTION_REF=ba7321e11074f9e387a0634e653d09b115d576cd

work=$(mktemp -d)
trap 'docker run --rm -v "$work":/w alpine rm -rf /w/out >/dev/null 2>&1 || :; rm -rf "$work"' EXIT
mkdir -p "$work/in" "$work/out"

rm -f dist/sheaf-*.tar.gz
uv build --sdist --quiet
packaging/arch/render.sh dist/sheaf-*.tar.gz > "$work/in/PKGBUILD"
cp dist/sheaf-*.tar.gz packaging/appimage/make-appimage.sh "$work/in/"
curl -fsSL "https://raw.githubusercontent.com/pkgforge-dev/anylinux-setup-action/$SETUP_ACTION_REF/setup.sh" \
    -o "$work/in/setup.sh"

cat > "$work/in/run.sh" <<'EOF'
set -eu
sh /in/setup.sh
get-debloated-pkgs --add-common --prefer-nano
useradd -m builder
echo 'builder ALL=(ALL) NOPASSWD: ALL' > /etc/sudoers.d/builder
mkdir /pkg && cp /in/PKGBUILD /in/sheaf-*.tar.gz /pkg && chown -R builder /pkg
(cd /pkg && sudo -u builder makepkg --syncdeps --rmdeps --noconfirm --nocheck)
pacman -U --noconfirm /pkg/sheaf-*.pkg.tar.zst
mkdir /build && cd /build
sh /in/make-appimage.sh
cp dist/sheaf-*.AppImage* /out/
EOF

docker run --rm -v "$work/in":/in:ro -v "$work/out":/out \
    ghcr.io/pkgforge-dev/archlinux:latest sh /in/run.sh

mkdir -p dist
cp "$work"/out/sheaf-*.AppImage* dist/
chmod +x dist/sheaf-*.AppImage
ls -la dist/sheaf-*.AppImage*
