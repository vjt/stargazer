# The compilers for the INDIGO drivers that packaging/build.sh makes, for both processors, and the source of those that are not ours.
FROM debian:trixie-slim
RUN dpkg --add-architecture armhf && dpkg --add-architecture arm64 && apt-get -qq update \
 && apt-get -qq install -y --no-install-recommends binutils gcc-arm-linux-gnueabihf gcc-aarch64-linux-gnu \
    libc6-dev:armhf libc6-dev:arm64 libusb-1.0-0-dev:armhf libusb-1.0-0-dev:arm64 ca-certificates git

# INDIGO 3.0-12. git checks the content against the commit's own hash.
ARG COMMIT=85730cbd58c90c62eff2712761515ba3e3a56e49
WORKDIR /drivers
RUN git init -q . \
 && git sparse-checkout set --no-cone /indigo_drivers/ccd_ptp/ /indigo_drivers/mount_lx200/*.c /indigo_drivers/mount_lx200/*.h \
 && git fetch -q --depth 1 --filter=blob:none https://github.com/indigo-astronomy/indigo.git "$COMMIT" \
 && git -c remote.origin.url=https://github.com/indigo-astronomy/indigo.git -c remote.origin.promisor=true checkout -q FETCH_HEAD
# A Canon without a card offered to write on it, and then the pictures were lost.
# A StarGO that has just been switched on does not know where it looks: now it says so, and can be told that it is at its home.
# And its arrows turn the motor, not the sky: in the west of the meridian north goes to the south. Now one can choose.
# And after a sync it reports for a moment where it was before, which was taken for a sync that failed.
# And the light of its polar scope can be set, and the speeds of its arrows; and it no longer stops and starts for an order that changes nothing.
# And while it moves its position is read more often.
COPY ccd_ptp.patch mount_lx200.patch /
RUN git apply /ccd_ptp.patch /mount_lx200.patch
