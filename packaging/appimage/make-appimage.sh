#!/bin/sh
# Build the AppImage from the installed Arch package, with quick-sharun
# (https://github.com/pkgforge-dev/Anylinux-AppImages).
#
# Runs in an Arch container prepared by pkgforge-dev/anylinux-setup-action,
# with debloated packages and the `sheaf` package already installed; see the
# appimage job in .github/workflows/release.yml. Writes the AppImage and its
# .zsync to ./dist.
#
# quick-sharun bundles everything, Python, GTK 4 and glibc included, so the
# result runs on any distro without anything installed but the kernel.

set -eu

ARCH=$(uname -m)
VERSION=$(pacman -Q sheaf | awk '{print $2}' | cut -d- -f1)
export ARCH VERSION
export OUTPATH=./dist
export UPINFO="gh-releases-zsync|nicojeske|sheaf|latest|sheaf-$ARCH.AppImage.zsync"
export DESKTOP=/usr/share/applications/dev.njeske.Sheaf.desktop
export ICON=/usr/share/icons/hicolor/scalable/apps/dev.njeske.Sheaf.svg
export DEPLOY_PYTHON=1
export DEPLOY_GTK=1
export GTK_DIR=gtk-4.0
export STARTUPWMCLASS=dev.njeske.Sheaf
export GTK_CLASS_FIX=1
# libsane reads its configuration from a path compiled in at build time;
# point it into the AppImage. (Its backend directory, /usr/lib/sane, is also
# compiled in, but quick-sharun finds and patches that one by itself.)
export PATH_MAPPING='
	/etc/sane.d:${SHARUN_DIR}/etc/sane.d
'
SITE=$(python3 -c 'import sysconfig; print(sysconfig.get_path("platlib"))')

# The compiled modules of the Python dependencies are listed so their
# libraries get bundled too: quick-sharun finds libraries by tracing a short
# run of the app, and img2pdf/pikepdf are only imported when exporting, while
# Pillow's lazily loaded formats need libraries of their own.
quick-sharun \
	/usr/bin/sheaf \
	/usr/lib/libgirepository* \
	/usr/bin/scanimage \
	/usr/lib/sane/libsane-canon_dr.so* \
	"$SITE"/PIL/*.so \
	"$SITE"/pikepdf/*.so \
	"$SITE"/lxml/*.so

# SANE configuration: only the one backend Sheaf drives, and that backend's
# own config, which holds the USB ids it probes.
mkdir -p ./AppDir/etc/sane.d
echo canon_dr > ./AppDir/etc/sane.d/dll.conf
cp /etc/sane.d/canon_dr.conf ./AppDir/etc/sane.d/

quick-sharun --make-appimage

# Fixed names, so releases/latest/download/sheaf-x86_64.AppImage always
# works. The .zsync records the name of the file it describes, so it is made
# again for the new name rather than renamed.
cd "$OUTPATH"
for f in ./*.AppImage; do
	mv "$f" "sheaf-$ARCH.AppImage"
done
rm -f ./*.zsync
zsyncmake -u "sheaf-$ARCH.AppImage" "sheaf-$ARCH.AppImage"
ls -la
