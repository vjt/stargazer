#!/bin/sh
# Can a page of another web site, open in a browser at home, command the telescope?
# INDIGO does not look at where a page comes from; the gate does.
# Which telescope: there is no default (README.md, "The scripts").
: "${INDIGO_URL:?is not set}" "${PROJECT:?is not set}"
export COMPOSE_PROJECT_NAME="$PROJECT"
cd "$(dirname "$0")/.." || exit 1

# usage: try URL ORIGIN [command that runs curl elsewhere]
try() {
    url=$1 origin=$2; shift 2
    "$@" curl --silent --output /dev/null --max-time 2 --write-out '%{http_code}\n' --http1.1 \
        --header 'Upgrade: websocket' --header 'Connection: Upgrade' \
        --header 'Sec-WebSocket-Version: 13' --header 'Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==' \
        ${origin:+--header "Origin: $origin"} "$url"
}

GATE=http${INDIGO_URL#ws}
echo "101 = accepted, 403 = refused"
echo "through the gate, no Origin (a program):     $(try "$GATE" '')"
echo "through the gate, Origin of its own page:    $(try "$GATE" "${GATE%/}")"
echo "through the gate, Origin of another site:    $(try "$GATE" https://evil.example)"
echo "through the gate, Origin null (a file):      $(try "$GATE" null)"
echo "straight to INDIGO, Origin of another site:  $(try http://indigo:7624/ https://evil.example docker compose exec -T gate)"
