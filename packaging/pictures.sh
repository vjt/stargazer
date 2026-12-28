#!/bin/sh
# packaging/pictures.sh   makes dist/stargazer-pictures_<version>_all.deb from app/pictures (docker/pictures/recipe.py).
#
# A package of its own: it is a hundred times larger than the app and changes once in a year. The app works without it, with no pictures.
set -eu
cd "$(dirname "$0")/.."
[ -s app/pictures/index.json ] || { echo "app/pictures is not there: docker/pictures/recipe.py" >&2; exit 1; }
[ -z "$(git status --porcelain -- docker/pictures packaging/pictures.sh)" ] || { echo "docker/pictures has changes that are not committed" >&2; exit 1; }
SOURCE_DATE_EPOCH=$(git log -1 --format=%ct -- docker/pictures packaging/pictures.sh); export SOURCE_DATE_EPOCH
VERSION=0.$(date -u -d "@$SOURCE_DATE_EPOCH" +%Y%m%d.%H%M)

root=$(mktemp -d); trap 'rm -rf "$root"' EXIT
mkdir -p "$root/DEBIAN" "$root/usr/share/stargazer/app/pictures" "$root/usr/share/doc/stargazer-pictures" dist
cp app/pictures/*.webp app/pictures/index.json "$root/usr/share/stargazer/app/pictures/"
cp docker/pictures/LICENSE-pictures.txt "$root/usr/share/doc/stargazer-pictures/copyright"
python3 - app/pictures/index.json >> "$root/usr/share/doc/stargazer-pictures/copyright" <<'END'
import json, sys
print("\n\nThe photographs are from Wikimedia Commons, made smaller and saved as WebP. Each is under its own licence, with its author:\n")
for name, one in sorted(json.load(open(sys.argv[1])).items()):
    for photo in one.get("photos", []):
        print(f"{name}: {photo['author']}, {photo['licence']}, {photo['page']}")
END
cat > "$root/DEBIAN/control" <<END
Package: stargazer-pictures
Version: $VERSION
Architecture: all
Maintainer: stargazer <root@localhost>
Installed-Size: $(du -sk "$root/usr" | cut -f1)
Enhances: stargazer
Section: science
Priority: optional
Description: pictures of the sky for Stargazer
 Photographs by people who gave them away, each with its author, and the Digitized Sky Survey around 1500 objects.
 Not to be sold: see /usr/share/doc/stargazer-pictures/copyright.
END
chmod -R u=rwX,go=rX "$root"
find "$root" -exec touch -h -d "@$SOURCE_DATE_EPOCH" {} +
dpkg-deb --root-owner-group -Znone -b "$root" "dist/stargazer-pictures_${VERSION}_all.deb"  # WebP does not get any smaller
