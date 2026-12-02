#!/usr/bin/env bash
# Render PKGBUILD.in for a built sdist.
#
#   packaging/arch/render.sh dist/sheaf-0.1.0.tar.gz > PKGBUILD
set -euo pipefail

sdist=$1
name=$(basename "$sdist")
version=${name#sheaf-}
version=${version%.tar.gz}
sha256=$(sha256sum "$sdist" | cut -d' ' -f1)

sed -e "s/@VERSION@/$version/" -e "s/@SHA256@/$sha256/" \
    "$(dirname "$0")/PKGBUILD.in"
