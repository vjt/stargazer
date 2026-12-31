#!/bin/sh
# INDIGO's own access control: a master token and a token for the Mount Agent.
# Restarts the INDIGO container with them, tries, and puts it back as it was.
# Which telescope: there is no default (README.md, "The scripts").
: "${INDIGO_URL:?is not set}" "${PROJECT:?is not set}"
export COMPOSE_PROJECT_NAME="$PROJECT"
cd "$(dirname "$0")/.." || exit 1
tmp=$(mktemp -d -p "${TMPDIR:-$HOME/.cache/tmp}") || exit 1
trap 'docker compose up -d indigo >/dev/null 2>&1; rm -rf "$tmp"' EXIT
printf 'c0ffee Mount Agent\n' > "$tmp/acl"; chmod 755 "$tmp"; chmod 644 "$tmp/acl"
cat > "$tmp/override.yaml" <<YAML
services:
  indigo:
    command: [--disable-bonjour, --enable-info, -T, bada55, -a, /acl, indigo_mount_simulator, indigo_ccd_simulator, indigo_agent_mount, indigo_agent_guider, indigo_agent_imager, indigo_agent_scripting, indigo_agent_config]
    volumes: ["$tmp/acl:/acl:ro"]
YAML
docker compose -f compose.yaml -f "$tmp/override.yaml" up -d indigo 2>/dev/null
until curl -sf -o /dev/null "http${INDIGO_URL#ws}mng.html"; do sleep 0.2; done
sleep 2
python3 scripts/with_token.py
docker compose logs --no-log-prefix --since 1m indigo | grep -iE 'token|acl|protect' | head -5
