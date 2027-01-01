# The compilers for what packaging/build.sh and docker/indigo take from here, for both processors, and the source of what is not ours.
# The same Debian as the package of INDIGO (gcc 12.2): in a newer one a time_t of armhf has 64 bits, and in its server and agents it has 32.
FROM debian:bookworm-slim@sha256:8fc23199a66929a35c183c2592c022cd5a99f07fd512fc0e1b9cee4b7329fe2c
RUN dpkg --add-architecture armhf && dpkg --add-architecture arm64 && apt-get -qq update \
 && apt-get -qq install -y --no-install-recommends binutils make g++-arm-linux-gnueabihf g++-aarch64-linux-gnu ca-certificates git \
    $(for a in armhf arm64; do for l in libc6 libusb-1.0-0 libudev libavahi-client libavahi-compat-libdnssd zlib1g; do echo $l-dev:$a; done; done)

# INDIGO 3.0-12. git checks the content against the commit's own hash.
ARG COMMIT=85730cbd58c90c62eff2712761515ba3e3a56e49
WORKDIR /drivers
RUN git init -q . \
 && git sparse-checkout set --no-cone /indigo_drivers/ccd_ptp/ /indigo_drivers/mount_lx200/*.c /indigo_drivers/mount_lx200/*.h \
    /indigo_libs/*.c /indigo_libs/*.cpp /indigo_libs/indigo/ /indigo_libs/externals/libjpeg/ /indigo_libs/externals/libtiff/ /indigo_libs/externals/libraw/ /indigo_libs/externals/hidapi/ \
 && git fetch -q --depth 1 --filter=blob:none https://github.com/indigo-astronomy/indigo.git "$COMMIT" \
 && git -c remote.origin.url=https://github.com/indigo-astronomy/indigo.git -c remote.origin.promisor=true checkout -q FETCH_HEAD
COPY library.sh /
RUN for t in arm-linux-gnueabihf aarch64-linux-gnu; do /library.sh outside $t > /tmp/log 2>&1 || { tail -50 /tmp/log; exit 1; }; done

# A Canon without a card offered to write on it, and then the pictures were lost.
# A StarGO that has just been switched on does not know where it looks: now it says so, and can be told that it is at its home.
# And its arrows turn the motor, not the sky: in the west of the meridian north goes to the south. Now one can choose.
# And after a sync it reports for a moment where it was before, which was taken for a sync that failed.
# And the light of its polar scope can be set, and the speeds of its arrows; and it no longer stops and starts for an order that changes nothing.
# And while it moves its position is read more often.
# And one can choose whether it aligns with one star or with a model of many, and read how many stars that model has.
# And the library lost the last word about a property, when it was said while the word before was still being told (docs/findings.md).
# And it took hot points for stars in a dark sky of 8 bits, where more than half of the points are the same.
COPY ccd_ptp.patch mount_lx200.patch libindigo.patch last_word.c dark_sky.c /
RUN git apply /ccd_ptp.patch /mount_lx200.patch /libindigo.patch \
 && for t in arm-linux-gnueabihf aarch64-linux-gnu; do /library.sh inside $t; done \
 && if [ "$(uname -m)" = aarch64 ]; then for c in last_word dark_sky; do \
     aarch64-linux-gnu-gcc -std=gnu11 -DINDIGO_LINUX -Iindigo_libs /$c.c -o /$c -L/library/aarch64-linux-gnu -lindigo -Wl,--allow-shlib-undefined \
     && LD_LIBRARY_PATH=/library/aarch64-linux-gnu /$c || exit 1; done; fi
