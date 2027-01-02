# The sky: Stellarium Web Engine (AGPL-3.0), built from its source to WebAssembly.
# `stargazer sky` builds this and copies /sky to app/sky. Nothing of it runs on the host.

# The surfaces of the planets: 12 MB, from two sites, each file with its checksum.
FROM python:3.13-slim@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f AS surfaces
RUN pip3 install --no-cache-dir pillow==12.0.0 numpy==2.3.5
COPY surfaces.py /
RUN python3 -I /surfaces.py /surveys

FROM emscripten/emsdk:3.1.47-arm64@sha256:935e5866e762de2be74a3fe7e581866032940028b25a5b15c9622a10f03433a8 AS build
RUN pip3 install --no-cache-dir scons==4.8.1

# git checks the content against the commit's own hash.
ARG COMMIT=e7ed3c82f3deefc22fc9ad830c0b03f18cfb7c10
WORKDIR /src
RUN git init -q . \
 && git fetch -q --depth 1 https://github.com/Stellarium/stellarium-web-engine.git "$COMMIT" \
 && git checkout -q FETCH_HEAD

# The changes:
# - today's names of the emscripten options, and a function that it forgets by itself (without
#   it a file that does not arrive stops the engine);
# - no canvas.js: that file ties the engine to a page, ours runs in a worker (app/sky-worker.js);
# - make-assets.py, which puts the shaders into the engine, believed that it was in the wrong
#   folder, and did nothing;
# - a circle cannot be touched: ours marks where the telescope points, and hides nothing below it.
#   Nor can a star that only Gaia has: they are everywhere, and have no name;
# - a finger finds what is within 24 points of it, not 18, and else the large object that it is in;
# - a tile is asked for at once, not after 60 frames: an app that draws one frame a second when
#   nothing moves would wait for a minute. And those that are kept take 64 MB at most, not 256:
#   the fullest view of the sky needs 50, and a phone ends a page that takes too much;
# - two fingers stop at the widest field that the wheel has, 185 degrees: beyond it the sky shrinks to a ball;
# - a photo lies where it should (its place was not read, and its plane was bent), has an opacity
#   and a gray for the night, smaller copies of itself for when it is small, and gives its memory back;
# - a planet is a globe as soon as that is wider than its dot, with the size, the flattening, the pole and the
#   turn that the IAU gives it (the Moon with its libration), Jupiter turned by its Great Red Spot; the
#   dots of its moons are not larger than its disc; the small moons, whose places are of 2021, are left out.
COPY engine.patch /
RUN git apply /engine.patch
RUN emscons scons -j2 mode=release werror=0 build/stellarium-web-engine.js

# What the app loads: the engine, and from its sample data what is seen without a telescope.
# Left out: the pictures of the constellations, the French village of the horizon, comets,
# asteroids and satellites (their orbits age in weeks, and nobody would refresh them here).
COPY catalog.py places.csv LICENSE-surfaces.txt /
COPY --from=surfaces /surveys /sky/data/surveys
RUN set -eu; mkdir -p /sky/data/skycultures/western /sky/data/surveys; \
    cp build/stellarium-web-engine.js build/stellarium-web-engine.wasm /sky/; \
    cp LICENSE-AGPL-3.0.txt /LICENSE-surfaces.txt /sky/; echo "$COMMIT" > /sky/COMMIT; \
    cd apps/test-skydata; \
    cp -r stars dso /sky/data/; \
    cp -r surveys/milkyway surveys/sso/sun /sky/data/surveys/; \
    cp skycultures/western/index.json skycultures/western/description.md /sky/data/skycultures/western/; \
    mkdir /sky/data/zero; echo "Orizzonte" > /sky/data/zero/description.en.utf8; \
    python3 -I /catalog.py /sky/data > /sky/catalog.json; \
    gzip -9kn /sky/*.js /sky/*.wasm /sky/catalog.json /sky/data/skycultures/western/index.json; \
    chmod -R a+rX /sky
