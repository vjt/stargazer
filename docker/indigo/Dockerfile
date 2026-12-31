# INDIGO server, from the package that INDIGO publishes.
#
# The apt repository of INDIGO is not signed, so nothing here can prove who
# built the package. The checksum only fixes the bytes. See docs/findings.md.
FROM debian:trixie-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979 AS indigo

ARG INDIGO_VERSION=3.0-12
ARG INDIGO_SHA256=9e1aa75a05ffe27646e97b3501450d162f1143b7451fdd5640a7b89d7c996d71

# The libraries come from Debian, whose repository is signed.
# The package is unpacked, not installed: its maintainer scripts never run.
# Only its usr and etc are taken: its lib holds udev rules and systemd units,
# and unpacking that over / would replace the /lib link of Debian.
RUN set -eu; \
    apt-get update; \
    apt-get install -y --no-install-recommends \
        ca-certificates curl \
        libusb-1.0-0 libgudev-1.0-0 libavahi-compat-libdnssd1 libudev1; \
    deb=/root/indigo.deb; \
    curl -fsSL -o "$deb" "https://indigo-astronomy.github.io/indigo_ppa/ppa/pool/main/i/indigo3/indigo3-${INDIGO_VERSION}-arm64.deb"; \
    echo "${INDIGO_SHA256}  $deb" | sha256sum -c -; \
    dpkg-deb -x "$deb" /root/indigo; \
    cp -a /root/indigo/usr/. /usr/; \
    cp -a /root/indigo/etc/. /etc/; \
    rm -r "$deb" /root/indigo; \
    apt-get purge -y --auto-remove curl ca-certificates; \
    rm -rf /var/lib/apt/lists/*; \
    ldconfig; \
    ! ldd /usr/bin/indigo_server | grep 'not found'

# The brake of the movements by hand is ours, and INDIGO's library has a patch: the same two as in the package (packaging/build.sh).
FROM stargazer-drivers AS ours
COPY --from=indigo /usr/include/indigo /usr/include/indigo
COPY drivers/aux_brake /brake
RUN aarch64-linux-gnu-gcc -std=gnu11 -O2 -s -fPIC -shared -w -DINDIGO_LINUX -I/usr/include/indigo /brake/*.c -o /indigo_aux_brake.so -L/library/aarch64-linux-gnu -lindigo -Wl,--allow-shlib-undefined

FROM indigo
COPY --from=ours /indigo_aux_brake.so /library/aarch64-linux-gnu/libindigo.so /usr/lib/
RUN useradd --uid 10001 --create-home --home-dir /home/indigo --shell /usr/sbin/nologin indigo
USER 10001:10001
ENV HOME=/home/indigo
WORKDIR /home/indigo
# Pictures and guiding logs go here. INDIGO makes the folder with the first picture: a log that comes before it is lost,
# and only INDIGO's own log says so. A new volume gets the folder from here.
# The gate shows what the keeper writes there (/book/), so others may look in.
RUN mkdir /home/indigo/indigo_image_cache && chmod 755 /home/indigo
EXPOSE 7624
ENTRYPOINT ["/usr/bin/indigo_server"]
