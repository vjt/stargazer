#!/bin/sh
# packaging/stars.sh   makes dist/stargazer-stars_<version>_all.deb from app/stars (docker/stars/recipe.py).
#
# A package of its own, like the pictures: large, and made once. Without it the sky ends at magnitude 7.
set -eu
cd "$(dirname "$0")/.."
[ -s app/stars/properties ] || { echo "app/stars is not there: docker/stars/recipe.py" >&2; exit 1; }
[ -z "$(git status --porcelain -- docker/stars packaging/stars.sh)" ] || { echo "docker/stars has changes that are not committed" >&2; exit 1; }
SOURCE_DATE_EPOCH=$(git log -1 --format=%ct -- docker/stars packaging/stars.sh); export SOURCE_DATE_EPOCH
VERSION=0.$(date -u -d "@$SOURCE_DATE_EPOCH" +%Y%m%d.%H%M)

root=$(mktemp -d); trap 'rm -rf "$root"' EXIT
mkdir -p "$root/DEBIAN" "$root/usr/share/stargazer/app" "$root/usr/share/doc/stargazer-stars" dist
cp -r app/stars "$root/usr/share/stargazer/app/"
cat > "$root/usr/share/doc/stargazer-stars/copyright" <<END
Positions, magnitudes and colours of stars from Gaia Data Release 3, moved to the year 2027, as tiles for Stellarium Web Engine.
Gaia data are distributed by ESA under the CC BY-NC 3.0 IGO licence (https://www.cosmos.esa.int/web/gaia-users/license): these tiles too, not to be sold.

This work has made use of data from the European Space Agency (ESA) mission Gaia (https://www.cosmos.esa.int/gaia), processed by the Gaia
Data Processing and Analysis Consortium (DPAC, https://www.cosmos.esa.int/web/gaia/dpac/consortium). Funding for the DPAC has been provided
by national institutions, in particular the institutions participating in the Gaia Multilateral Agreement.
END
cat > "$root/DEBIAN/control" <<END
Package: stargazer-stars
Version: $VERSION
Architecture: all
Maintainer: stargazer <root@localhost>
Installed-Size: $(du -sk "$root/usr" | cut -f1)
Enhances: stargazer
Section: science
Priority: optional
Description: the faint stars for Stargazer's sky
 37 million stars of Gaia DR3, to magnitude 15. They appear as one looks nearer.
 Not to be sold: see /usr/share/doc/stargazer-stars/copyright.
END
chmod -R u=rwX,go=rX "$root"
find "$root" -exec touch -h -d "@$SOURCE_DATE_EPOCH" {} +
dpkg-deb --root-owner-group -Znone -b "$root" "dist/stargazer-stars_${VERSION}_all.deb"  # the tiles are compressed already
