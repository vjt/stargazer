#!/bin/sh
# A finger holds a direction key and the WiFi goes away: no goodbye, no reset, nothing.
# How long does the mount go on? The phone is a container that loses its network cable.
#
# usage: lost.sh [gate|indigo]   through the gate, or straight to INDIGO
# Which telescope: there is no default (README.md, "The scripts").
: "${INDIGO_URL:?is not set}" "${PROJECT:?is not set}"
export COMPOSE_PROJECT_NAME="$PROJECT"
cd "$(dirname "$0")/.." || exit 1
case "${1:-gate}" in
gate) network="${PROJECT}_door" address=gate:8080 ;;
indigo) network="${PROJECT}_closed" address=indigo:7624 ;;
*) sed -n '2,6s/^# *//p' "$0"; exit 2 ;;
esac
IMAGE=$(sed -n 's/^ *image: \(nginx.*\)/\1/p' compose.yaml)
trap 'docker rm -f "$PROJECT-lost-phone" >/dev/null 2>&1' EXIT
docker run -d --rm --name "$PROJECT-lost-phone" --network "$network" --cap-drop ALL --security-opt no-new-privileges \
    --read-only --user 101:101 --memory 64m --entrypoint perl "$IMAGE" -MIO::Socket::INET -e '
    my $s = IO::Socket::INET->new(shift) or die "no connection: $!";
    sub say_ { my $t = shift; my $n = length $t;
        print $s pack("CC", 0x81, 0x80 | ($n < 126 ? $n : 126)), ($n < 126 ? "" : pack("n", $n)), "\0\0\0\0", $t; $s->flush }
    print $s join("\r\n", "GET / HTTP/1.1", "Host: gate:8080", "Upgrade: websocket", "Connection: Upgrade",
        "Sec-WebSocket-Version: 13", "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==", "", ""); $s->flush;
    sysread($s, my $b, 4096);
    say_(q({"getProperties":{"version":512,"client":"lost"}}));
    say_(q({"newSwitchVector":{"device":"Mount Agent","name":"MOUNT_SLEW_RATE","items":[{"name":"FIND","value":true}]}}));
    say_(q({"newSwitchVector":{"device":"Mount Agent","name":"MOUNT_MOTION_DEC","items":[{"name":"NORTH","value":true}]}}));
    1 while sysread($s, $b, 65536);' $address >/dev/null || exit 1
python3 scripts/lost.py "$network" "$PROJECT-lost-phone"
