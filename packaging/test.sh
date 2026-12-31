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
# With the drivers of the real devices too: there are none here, but each must be able to load.
real=$(cd /usr/lib/stargazer/indigo/lib; ls indigo_mount_*.so indigo_ccd_*.so | grep -v simulator | sed 's/\.so$//' | tr '\n' ' ')
command=$(sed -n 's/^ExecStart=//p' $unit | sed "s/\$DRIVERS/$DRIVERS $real/")
install -d -o stargazer /var/lib/stargazer/indigo_image_cache /var/lib/stargazer
cd /var/lib/stargazer
HOME=/var/lib/stargazer setpriv --reuid stargazer --regid stargazer --clear-groups $command >/tmp/indigo.log 2>&1 &
unit=/usr/lib/systemd/system/stargazer-keeper.service
install -d -o stargazer /var/lib/stargazer/keeper /run/stargazer
keep() {
    env $(sed -n 's/^Environment=//p' $unit) STATE_DIRECTORY=/var/lib/stargazer/keeper RUNTIME_DIRECTORY=/run/stargazer setpriv --reuid stargazer --regid stargazer --clear-groups $(sed -n 's/^ExecStart=//p' $unit) >>/tmp/keeper.log 2>&1 &
    keeper=$!
}
keep
/usr/lib/stargazer/web-setup
nginx -c /usr/share/stargazer/nginx.conf

ask() { curl -s -m 5 "$@"; }
n=0; until ask -f -o /dev/null http://localhost/mng.html; do
    n=$((n + 1)); [ $n -lt 60 ] || { echo "INDIGO does not answer"; cat /tmp/indigo.log; exit 1; }; sleep 1
done
echo "INDIGO answers after $n s"
until ask -f http://localhost/keeper; do n=$((n + 1)); [ $n -lt 60 ] || { echo "the keeper does not answer"; cat /tmp/keeper.log; exit 1; }; sleep 1; done
for d in $real indigo_aux_brake; do grep -o "Driver $d .* loaded" /tmp/indigo.log || { echo "$d does not load"; cat /tmp/indigo.log; exit 1; }; done
for f in "" main.js sky/stellarium-web-engine.wasm; do
    code=$(ask -o /dev/null -w '%{http_code}' "http://localhost/app/$f"); echo "/app/$f $code"
    [ "$code" = 200 ]
done
hello() { ask -N -i -H 'Connection: Upgrade' -H 'Upgrade: websocket' -H 'Sec-WebSocket-Version: 13' -H 'Sec-WebSocket-Key: c3RhcmdhemVyc3Rhcmdheg==' -H "Origin: $1" http://localhost/ | head -1 | tr -d '\r'; }
echo "WebSocket from its own page: $(hello http://localhost)"
echo "WebSocket from another page: $(hello http://example.org)"
hello http://localhost | grep -q ' 101 '
hello http://example.org | grep -q ' 403 '

# The keeper: is it there, does it stand between a phone and INDIGO, STOP past it, its book, and nothing but STOP when it is dead.
code() { ask -o /dev/null -w '%{http_code}' "$@"; }
cat > /tmp/said.mjs <<'JS'
import { createRequire } from 'node:module';
const { WebSocket } = createRequire(import.meta.url)('ws'), line = new WebSocket('ws://localhost/'), names = new Set();
line.on('open', () => line.send(JSON.stringify({ getProperties: { version: 512, client: 'test' } })));
line.on('message', data => { const [body] = Object.values(JSON.parse(data)); if (body?.device) names.add(body.device); });
line.on('error', () => {});
setTimeout(() => { console.log(['Keeper', 'Brake', 'Mount Agent'].filter(n => names.has(n)).join(' ')); process.exit(); }, 1500);
JS
mkdir -p /var/lib/stargazer/indigo_image_cache/book; echo path > /var/lib/stargazer/indigo_image_cache/book/2026-12-29.txt
echo "keeper: /keeper $(code http://localhost/keeper), a phone hears $(node /tmp/said.mjs); /stop $(ask -X POST -H 'X-Stop: test' http://localhost/stop -w ' %{http_code}'), another page $(code -X POST -H 'Origin: http://example.org' http://localhost/stop); /book/ $(code http://localhost/book/) $(ask http://localhost/book/2026-12-29.txt), written $(code -X PUT -d x http://localhost/book/2026-12-29.txt)"
[ "$(code http://localhost/keeper)$(node /tmp/said.mjs)$(code -X POST http://localhost/stop)$(code -X POST -H 'Origin: http://example.org' http://localhost/stop)" = "204Keeper Brake Mount Agent200403" ]
[ "$(ask http://localhost/book/2026-12-29.txt)$(code -X PUT -d x http://localhost/book/2026-12-29.txt)" = path403 ]
# To delete is for INDIGO's files only: 404 is INDIGO's own word, 403 the gate's.
deletes="$(code -X DELETE http://localhost/files/none) $(code -X DELETE -H 'Origin: http://example.org' http://localhost/files/none) $(code -X DELETE http://localhost/none)"
echo "DELETE of a file that is not there, from another page, elsewhere: $deletes"
[ "$deletes" = "404 403 403" ]
kill -9 $keeper; sleep 1
echo "keeper dead: /keeper $(code http://localhost/keeper), a phone hears $(node /tmp/said.mjs), /stop $(code -X POST http://localhost/stop)"
[ "$(code http://localhost/keeper)$(node /tmp/said.mjs)$(code -X POST http://localhost/stop)" = 502200 ]
keep; n=0; until [ "$(ask http://localhost:7625/mount)" = none ]; do n=$((n + 1)); [ $n -lt 20 ] || { echo "the keeper does not come back"; cat /tmp/keeper.log; exit 1; }; sleep 0.5; done
echo "there again: /keeper $(code http://localhost/keeper), its /mount through the gate $(code http://localhost/mount), and $(grep -c '"who":"keeper"' /var/lib/stargazer/keeper/keeper.json) alert"
[ "$(code http://localhost/mount)$(grep -c '"who":"keeper"' /var/lib/stargazer/keeper/keeper.json)" = 4041 ]

# The equipment: one file, written by nginx for our own page and for nobody else, and still there after the next start.
gear() { ask -o /dev/null -w '%{http_code}' "$@" http://localhost/gear.json; }
setup='{"eye":1}'
echo "/gear.json $(gear), another page $(gear -X PUT -d '{}' -H 'Origin: http://example.org'), too large $(head -c 70000 /dev/zero | gear -X PUT --data-binary @-), ours $(gear -X PUT -d "$setup" -H 'Origin: http://localhost'), then $(ask http://localhost/gear.json)"
[ "$(ask http://localhost/gear.json)$(gear -X DELETE)" = "${setup}405" ]

# The list of darks: a name is written once, a file can be taken away and a folder cannot, and all of it is still there after the next start.
darks() { name=$1; shift; ask -o /dev/null -w '%{http_code}' "$@" "http://localhost/darks/$name"; }
echo "/darks/ $(darks made/), another page $(darks made/1.txt -X PUT -d x -H 'Origin: http://example.org'), ours $(darks made/1.txt -X PUT -d x) and once more $(darks made/1.txt -X PUT -d y), archive $(darks archive.txt -X PUT -d x) $(darks archive.txt -X PUT -d z)"
[ "$(ask http://localhost/darks/made/1.txt)$(ask http://localhost/darks/archive.txt)" = xz ]
[ "$(darks made/ -X DELETE)$(darks made/1.txt -X DELETE)$(ls /var/lib/stargazer/darks)" = "409204archive.txt
made" ]

# https. First with the authority that the machine made: its certificates, their dates, its key gone. Then under another name, then with a certificate of ours.
web=/run/stargazer-web own=/etc/stargazer/own me=$(uname -n).local
over() { ask -o /dev/null -w '%{http_code}' --cacert "$1" --connect-to "::localhost:443" "https://$2/app/"; }
again() { /usr/lib/stargazer/web-setup 2>/dev/null; nginx -c /usr/share/stargazer/nginx.conf -s reload; sleep 1; }
ask http://localhost/ca.crt -o /tmp/ca.crt -w '/ca.crt %{http_code} %{content_type}\n'
echo "https://$me $(over /tmp/ca.crt "$me"), https://10.42.0.1 $(over /tmp/ca.crt 10.42.0.1), $(ask http://localhost/https.json)"
[ "$(over /tmp/ca.crt "$me")$(over /tmp/ca.crt 10.42.0.1)$(over /tmp/ca.crt 10.42.0.2)" = 200200000 ]
[ "$(ask http://localhost/https.json)" = "{\"names\": [\"$me\",\"10.42.0.1\"], \"ca\": true}" ]
for f in "$own"/2*.pem; do
    from=$(date -d "$(openssl x509 -in "$f" -noout -startdate | cut -d= -f2)" +%s) to=$(date -d "$(openssl x509 -in "$f" -noout -enddate | cut -d= -f2)" +%s)
    [ $(((to - from) / 86400)) -le 825 ]
    openssl verify -x509_strict -attime $((from + 86400)) -CAfile /tmp/ca.crt "$f" >/dev/null
    [ -z "${end:-}" ] || [ "$from" -lt "$end" ]; end=$to
done
echo "$(ls "$own"/2*.pem | wc -l) certificates, the last ends $(date -d "@$end" +%F); private keys left: $(grep -rl 'PRIVATE KEY' /etc/stargazer /run /tmp 2>/dev/null | tr '\n' ' ')"
[ "$(grep -rl 'PRIVATE KEY' /etc/stargazer /run /tmp 2>/dev/null)" = "$own/privkey.pem" ]
before=$(cat "$own/ca.crt"); again; [ "$before" = "$(cat "$own/ca.crt")" ]
echo telescope.example.org > /etc/stargazer/name; again
ask http://localhost/ca.crt -o /tmp/ca2.crt
echo "https://telescope.example.org $(over /tmp/ca2.crt telescope.example.org), hosts: $(grep stargazer /etc/hosts)"
[ "$(over /tmp/ca2.crt telescope.example.org)$(over /tmp/ca2.crt "$me")$(over /tmp/ca.crt "$me")" = 200200000 ]
[ "$(grep -c '^10.42.0.1 telescope.example.org # stargazer$' /etc/hosts)" = 1 ]
mkdir -p /etc/stargazer/web
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -noenc -days 9 -subj /CN=ours -addext subjectAltName=DNS:telescope.example.org \
    -keyout /etc/stargazer/web/privkey.pem -out /etc/stargazer/web/fullchain.pem 2>/dev/null
again
echo "a certificate of ours: $(over /etc/stargazer/web/fullchain.pem telescope.example.org), /ca.crt $(ask -o /dev/null -w '%{http_code}' http://localhost/ca.crt), $(ask http://localhost/https.json)"
[ "$(over /etc/stargazer/web/fullchain.pem telescope.example.org)$(ask -o /dev/null -w '%{http_code}' http://localhost/ca.crt)" = 200404 ]

# The button that switches off. systemd-socket-activate does what stargazer-off.socket does; systemctl only writes what it was told.
mkdir /tmp/stub; printf '#!/bin/sh\necho "$@" >> /tmp/told\n' > /tmp/stub/systemctl; chmod +x /tmp/stub/systemctl
systemd-socket-activate -l /run/stargazer-off.sock --accept --inetd -E PATH=/tmp/stub:$PATH /usr/lib/stargazer/off >/tmp/off.log 2>&1 &
sleep 1; chown www-data /run/stargazer-off.sock
press() { ask -o /dev/null -w '%{http_code}' "$@" http://localhost/off; }
echo "off: asked $(press -I), another page $(press -X POST -H 'Origin: http://example.org'), told: $(cat /tmp/told 2>/dev/null || echo nothing)"
[ ! -e /tmp/told ]
echo "off: pressed $(press -X POST -H 'Origin: http://localhost'), told: $(sleep 1; cat /tmp/told)"
[ "$(cat /tmp/told)" = poweroff ]

# The time of the phone. A machine whose clock a time server has set keeps it. Without the keeper nobody knows whether a mount is connected.
printf '#!/bin/sh\necho "date $@" >> /tmp/told\n' > /tmp/stub/date; printf '#!/bin/sh\ncat /tmp/ntp\n' > /tmp/stub/timedatectl; chmod +x /tmp/stub/*
systemd-socket-activate -l /run/stargazer-clock.sock --accept --inetd -E PATH=/tmp/stub:$PATH /usr/lib/stargazer/clock >/tmp/clock.log 2>&1 &
sleep 1; chown www-data /run/stargazer-clock.sock
tell() { ask -o /dev/null -w '%{http_code} ' -X POST -H "Origin: $1" -H "X-Time: $2" http://localhost/clock; }
echo no > /tmp/ntp; : > /tmp/told
set -- "$(tell http://example.org 1798466400.123)" "$(tell http://localhost 1798466400.123)" "$(tell http://localhost '1798466400; reboot')" "$(tell http://localhost '')" "$(echo yes > /tmp/ntp; tell http://localhost 1798466400.123)"
kill $keeper; sleep 1; set -- "$@" "$(echo no > /tmp/ntp; tell http://localhost 1798466400.123)"
echo "clock: another page, good, bad, none, already set, no keeper: $*, told: $(cat /tmp/told)"
[ "$(echo $*)" = "403 204 400 400 409 409" ]; [ "$(cat /tmp/told)" = "date -s @1798466400.123" ]
test -s /usr/share/doc/stargazer/INDIGO-LICENSE.md
IN
