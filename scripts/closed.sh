#!/bin/bash
# Proves that the INDIGO container has no way out.
# The same probe runs from the gate, which has a way out: it shows that the
# targets are alive and that a refusal comes from the network, not the probe.
set -u
# Which telescope: there is no default (README.md, "The scripts").
: "${INDIGO_URL:?is not set}" "${PROJECT:?is not set}"
export COMPOSE_PROJECT_NAME="$PROJECT"
cd "$(dirname "$0")/.."

router=$(ip -4 route show default | awk '{print $3; exit}')
lan=$(ip -4 route get "$router" | sed -n 's/.* src \([0-9.]*\).*/\1/p')
outside=$(getent ahostsv4 github.com | awk '{print $1; exit}')
bridge=$(docker network inspect "${PROJECT}_closed" --format '{{(index .IPAM.Config 0).Gateway}}')

probe() { # service host port
	docker compose exec -T "$1" timeout 4 bash -c "exec 3<>/dev/tcp/$2/$3" 2>/dev/null && echo reached || echo "no way"
}

printf '%-34s %-10s %s\n' target indigo gate
row() { printf '%-34s %-10s %s\n' "$1" "$(probe indigo "$2" "$3")" "$(probe gate "$2" "$3")"; }
row "control: the gate itself"       gate      8080
row "internet by address"            "$outside" 443
row "internet by name"               github.com 443
row "router, web"                    "$router" 80
row "router, dns"                    "$router" 53
row "this host, home address, ssh"   "$lan"    22
row "this host, home address, web"   "$lan"    443
row "this host, closed bridge, ssh"  "$bridge" 22

echo
echo "routes inside indigo:"
docker compose exec -T indigo cat /proc/net/route | awk '{print "  " $1, $2, $3, $8}'
echo "addresses of this host on the closed bridge (none expected):"
ip -4 -br address show "br-$(docker network inspect "${PROJECT}_closed" --format '{{printf "%.12s" .Id}}')" | awk '{print "  " $1, $2, $3}'
echo "ipv6 addresses inside indigo:"
docker compose exec -T indigo cat /proc/net/if_inet6 | awk '{print "  " $6, $1}'
