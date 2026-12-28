#!/bin/sh
# packaging/test.sh dist/stargazer_<version>_<arch>.deb   installs the package in an empty Debian, starts what its services start,
# and asks for the app and for INDIGO through nginx. No systemd in there: the units, the WiFi and the limits are not tried.
set -eu
deb=$(readlink -f "$1")
case $(dpkg-deb -f "$deb" Architecture) in
armhf) platform=linux/arm/v7 ;;
arm64) platform=linux/arm64 ;;
esac
docker run --rm -i --platform "$platform" -v "$deb:/stargazer.deb:ro" debian:trixie sh -eu <<'IN'
export DEBIAN_FRONTEND=noninteractive
echo "Debian $(cat /etc/debian_version), $(dpkg --print-architecture)"
apt-get -qq update
apt-get -qq install -y --no-install-recommends curl /stargazer.deb >/tmp/apt.log 2>&1 || { cat /tmp/apt.log; exit 1; }

unit=/usr/lib/systemd/system/stargazer-indigo.service
DRIVERS=$(sed -n 's/^DRIVERS=//p' /etc/stargazer/indigo.conf)
command=$(sed -n 's/^ExecStart=//p' $unit | sed "s/\$DRIVERS/$DRIVERS/")
install -d -o stargazer /var/lib/stargazer/indigo_image_cache /var/lib/stargazer
cd /var/lib/stargazer
HOME=/var/lib/stargazer setpriv --reuid stargazer --regid stargazer --clear-groups $command >/tmp/indigo.log 2>&1 &
nginx -c /usr/share/stargazer/nginx.conf

ask() { curl -s -m 5 "$@"; }
n=0; until ask -f -o /dev/null http://localhost/mng.html; do
    n=$((n + 1)); [ $n -lt 60 ] || { echo "INDIGO does not answer"; cat /tmp/indigo.log; exit 1; }; sleep 1
done
echo "INDIGO answers after $n s"
for f in "" main.js sky/stellarium-web-engine.wasm; do
    code=$(ask -o /dev/null -w '%{http_code}' "http://localhost/app/$f"); echo "/app/$f $code"
    [ "$code" = 200 ]
done
hello() { ask -N -i -H 'Connection: Upgrade' -H 'Upgrade: websocket' -H 'Sec-WebSocket-Version: 13' -H 'Sec-WebSocket-Key: c3RhcmdhemVyc3Rhcmdhegg==' -H "Origin: $1" http://localhost/ | head -1 | tr -d '\r'; }
echo "WebSocket from its own page: $(hello http://localhost)"
echo "WebSocket from another page: $(hello http://example.org)"
hello http://localhost | grep -q ' 101 '
hello http://example.org | grep -q ' 403 '

# The button that switches off. systemd-socket-activate does what stargazer-off.socket does; systemctl only writes what it was told.
mkdir /tmp/stub; printf '#!/bin/sh\necho "$@" >> /tmp/told\n' > /tmp/stub/systemctl; chmod +x /tmp/stub/systemctl
systemd-socket-activate -l /run/stargazer-off.sock --accept --inetd -E PATH=/tmp/stub:$PATH /usr/lib/stargazer/off >/tmp/off.log 2>&1 &
sleep 1; chown www-data /run/stargazer-off.sock
press() { ask -o /dev/null -w '%{http_code}' "$@" http://localhost/off; }
echo "off: asked $(press -I), another page $(press -X POST -H 'Origin: http://example.org'), told: $(cat /tmp/told 2>/dev/null || echo nothing)"
[ ! -e /tmp/told ]
echo "off: pressed $(press -X POST -H 'Origin: http://localhost'), told: $(sleep 1; cat /tmp/told)"
[ "$(cat /tmp/told)" = poweroff ]
test -s /usr/share/doc/stargazer/INDIGO-LICENSE.md
IN
