# The compilers for our INDIGO drivers, for both processors. packaging/build.sh builds and uses it.
FROM debian:trixie-slim
RUN dpkg --add-architecture armhf && dpkg --add-architecture arm64 && apt-get -qq update \
 && apt-get -qq install -y --no-install-recommends binutils gcc-arm-linux-gnueabihf gcc-aarch64-linux-gnu \
    libc6-dev:armhf libc6-dev:arm64 libusb-1.0-0-dev:armhf libusb-1.0-0-dev:arm64
