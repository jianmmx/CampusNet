#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
VERSION="$(awk '$1 == "Version:" { print $2; exit }' "$ROOT/DEBIAN/control")"
[[ "$VERSION" =~ ^[0-9]+[.][0-9]+[.][0-9]+$ ]] || { echo "Invalid package version" >&2; exit 1; }
STAGE="$(mktemp -d)"
trap 'rm -rf -- "$STAGE"' EXIT
cp -a "$ROOT/DEBIAN" "$ROOT/usr" "$STAGE/"
chmod 755 "$STAGE/DEBIAN" "$STAGE/usr/bin/campusnet-desktop"
chmod 644 "$STAGE/DEBIAN/control"
find "$STAGE/usr/lib/campusnet" -type f -name 'test_*.py' -delete
find "$STAGE" -type d -name '__pycache__' -prune -exec rm -rf {} +
dpkg-deb --root-owner-group --build "$STAGE" "$ROOT/campusnet-desktop_${VERSION}_all.deb"
echo "Created: $ROOT/campusnet-desktop_${VERSION}_all.deb"
