# Darkroom: the page, the books and Siril. Without the denoise, which is another image (denoise/Dockerfile).
# amd64 only: Siril publishes its AppImage for nothing else.
FROM debian:trixie-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979 AS siril
ARG VERSION=1.4.6 SHA256=8c4153252eb417fe63b7630d2d531e8ddc6dbfe8369f978aa234e5192dd0d4ff
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl
RUN curl -fsSL --retry 3 -o /siril.AppImage "https://free-astro.org/download/Siril-$VERSION-x86_64.AppImage" \
 && echo "$SHA256  /siril.AppImage" | sha256sum -c \
 && chmod +x /siril.AppImage && /siril.AppImage --appimage-extract > /dev/null && chmod -R a+rX /squashfs-root

FROM debian:trixie-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates libimage-exiftool-perl libraw23t64 python3 python3-numpy python3-pil \
 && rm -rf /var/lib/apt/lists/*
COPY --from=siril /squashfs-root /opt/siril
COPY service /app/service/
COPY page /app/page/
# Open to all, so that a new volume takes whatever user compose.yaml gives.
RUN mkdir -m 1777 /archive /state /work /catalogs
USER 1000:1000
EXPOSE 8080
ENTRYPOINT ["python3", "-B", "/app/service/main.py"]
CMD ["serve"]
