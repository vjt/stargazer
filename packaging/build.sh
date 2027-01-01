#!/bin/sh
# packaging/build.sh [armhf|arm64]   makes dist/stargazer_<version>_<arch>.deb: the app, the keeper, INDIGO and what starts them.
#
# INDIGO comes from the package that its authors publish. Their repository is not signed (docs/findings.md): the version and
# its hash are fixed here, its installation scripts never run, and only the files listed below are taken.
set -eu
cd "$(dirname "$0")/.."
ARCH=${1:-armhf}
INDIGO=3.0-12
case $ARCH in
armhf) SHA256=485f6903fd5bf3706fb1d1968a2ea43d2f94677f8c8362348bfd05548a72f231 TRIPLET=arm-linux-gnueabihf ;;
arm64) SHA256=9e1aa75a05ffe27646e97b3501450d162f1143b7451fdd5640a7b89d7c996d71 TRIPLET=aarch64-linux-gnu ;;
*) echo "no INDIGO known for $ARCH" >&2; exit 2 ;;
esac
# The server, its catalogue, the agents, the simulators, and the drivers of real devices that were read before (docs/findings.md).
FILES="bin/indigo_server lib/libindigocat.so
    lib/indigo_agent_mount.so lib/indigo_agent_guider.so lib/indigo_agent_imager.so lib/indigo_agent_scripting.so lib/indigo_agent_config.so
    lib/indigo_mount_simulator.so lib/indigo_ccd_simulator.so"
# What two QHY cameras are given by udev each time they are plugged in: without it they are not cameras yet.
FIRMWARE="QHY5II.HEX POLEMASTER.HEX"

[ -d app/sky ] || { echo "app/sky is not there: ./stargazer sky" >&2; exit 1; }
[ -z "$(git status --porcelain -- app keeper packaging drivers docker/drivers)" ] || { echo "app, keeper, packaging or drivers have changes that are not committed" >&2; exit 1; }
# The hour of the commit: it only grows, and a clone without history gives the same.
VERSION=0.$(TZ=UTC git log -1 --date=format-local:%Y%m%d.%H%M --format=%cd).g$(git rev-parse --short=7 HEAD)
SOURCE_DATE_EPOCH=$(git log -1 --format=%ct); export SOURCE_DATE_EPOCH

cache=${XDG_CACHE_HOME:-$HOME/.cache}/stargazer; mkdir -p "$cache" dist
deb=$cache/indigo3-$INDIGO-$ARCH.deb
[ -f "$deb" ] || { curl -fsSL -o "$deb.part" "https://indigo-astronomy.github.io/indigo_ppa/ppa/pool/main/i/indigo3/indigo3-$INDIGO-$ARCH.deb"; mv "$deb.part" "$deb"; }
echo "$SHA256  $deb" | sha256sum -c --quiet -

work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
root=$work/root; mkdir -p "$root/usr/share/stargazer" "$root/usr/lib/stargazer/indigo/bin" "$root/usr/lib/stargazer/indigo/lib"
dpkg-deb -x "$deb" "$work/indigo"
for f in $FILES; do cp "$work/indigo/usr/$f" "$root/usr/lib/stargazer/indigo/$f"; done
# Compiled here, from the source of that package: its library, its drivers of the Canon and of the StarGO, each with a patch (docker/drivers); and our own drivers.
docker build -q -t stargazer-drivers docker/drivers >/dev/null
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/drivers:/drivers/ours:ro" -v "$work/indigo/usr:/indigo:ro" -v "$root/usr/lib/stargazer/indigo/lib:/out" stargazer-drivers sh -euc '
    cp /library/'$TRIPLET'/libindigo.so /out/
    for d in indigo_drivers/* ours/*; do
        case $d in ours/*) warnings="-Wall -Wno-unknown-pragmas -Werror" ;; *) warnings=-w ;; esac
        '$TRIPLET'-gcc -std=gnu11 -O2 -s -fPIC -shared $warnings -DINDIGO_LINUX -I/indigo/include -I/indigo/include/indigo \
            $(ls $d/*.c | grep -v _main.c) -o /out/indigo_$(basename $d).so -L/indigo/lib -lindigo -lusb-1.0 -lm -Wl,--allow-shlib-undefined
    done'
cp -r packaging/files/. "$root/"
mkdir -p "$root/usr/lib/firmware/qhy"
for f in $FIRMWARE; do cp "$work/indigo/lib/firmware/qhy/$f" "$root/usr/lib/firmware/qhy/$f"; done
cp -r app keeper "$root/usr/share/stargazer/"
rm -rf "$root/usr/share/stargazer/app/pictures" "$root/usr/share/stargazer/app/stars"   # packaging/pictures.sh, packaging/stars.sh
cp -r packaging/DEBIAN "$root/"
sed -i "s/@VERSION@/$VERSION/; s/@ARCH@/$ARCH/; s/@INDIGO@/$INDIGO/" "$root/DEBIAN/control"
echo "$VERSION" > "$root/usr/share/stargazer/VERSION"
chmod -R u=rwX,go=rX "$root"
chmod 755 "$root/usr/lib/stargazer/indigo/bin/indigo_server"
chmod 755 "$root/usr/lib/stargazer/wifi-setup" "$root/usr/lib/stargazer/wifi-look-home" "$root/usr/lib/stargazer/web-setup" "$root/usr/lib/stargazer/off" "$root/usr/lib/stargazer/clock" "$root/usr/lib/stargazer/stand"
for f in postinst prerm postrm; do chmod 755 "$root/DEBIAN/$f"; done
find "$root" -exec touch -h -d "@$SOURCE_DATE_EPOCH" {} +
dpkg-deb --root-owner-group -Zxz -b "$root" "dist/stargazer_${VERSION}_$ARCH.deb"
