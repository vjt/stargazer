# The sky: Stellarium Web Engine (AGPL-3.0), built from its source to WebAssembly.
# `stargazer sky` builds this and copies /sky to app/sky. Nothing of it runs on the host.
FROM emscripten/emsdk:3.1.47-arm64@sha256:935e5866e762de2be74a3fe7e581866032940028b25a5b15c9622a10f03433a8 AS build
RUN pip3 install --no-cache-dir scons==4.8.1

# git checks the content against the commit's own hash.
ARG COMMIT=e7ed3c82f3deefc22fc9ad830c0b03f18cfb7c10
WORKDIR /src
RUN git init -q . \
 && git fetch -q --depth 1 https://github.com/Stellarium/stellarium-web-engine.git "$COMMIT" \
 && git checkout -q FETCH_HEAD

# Four changes:
# - today's names of the emscripten options, and a function that it forgets by itself (without
#   it a file that does not arrive stops the engine);
# - no canvas.js: that file ties the engine to a page, ours runs in a worker (app/sky-worker.js);
# - a circle cannot be touched: ours marks where the telescope points, and hides nothing below it;
# - a finger finds what is within 24 points of it, not 18.
COPY engine.patch /
RUN git apply /engine.patch
RUN emscons scons -j2 mode=release werror=0 build/stellarium-web-engine.js

# What the app loads: the engine, and from its sample data what is seen without a telescope.
# Left out: the pictures of the constellations, the French village of the horizon, comets,
# asteroids and satellites (their orbits age in weeks, and nobody would refresh them here).
COPY catalog.py /catalog.py
RUN set -eu; mkdir -p /sky/data/skycultures/western /sky/data/surveys; \
    cp build/stellarium-web-engine.js build/stellarium-web-engine.wasm /sky/; \
    cp LICENSE-AGPL-3.0.txt /sky/; echo "$COMMIT" > /sky/COMMIT; \
    cd apps/test-skydata; \
    cp -r stars dso /sky/data/; \
    cp -r surveys/milkyway surveys/sso/moon surveys/sso/sun /sky/data/surveys/; \
    cp skycultures/western/index.json skycultures/western/description.md /sky/data/skycultures/western/; \
    mkdir /sky/data/zero; echo "Orizzonte" > /sky/data/zero/description.en.utf8; \
    python3 -I /catalog.py . > /sky/catalog.json; \
    gzip -9kn /sky/*.js /sky/*.wasm /sky/catalog.json /sky/data/skycultures/western/index.json; \
    chmod -R a+rX /sky
