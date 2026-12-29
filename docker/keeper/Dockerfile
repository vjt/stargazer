# What the keeper runs on: Node and its WebSockets, both from Debian, as in the package.
FROM debian:trixie-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979
RUN apt-get update && apt-get install -y --no-install-recommends nodejs node-ws && rm -rf /var/lib/apt/lists/*
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin keeper
USER 10001:10001
WORKDIR /srv
ENTRYPOINT ["node", "keeper/main.js"]
