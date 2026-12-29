# An image with a false clock (compose.clock.yaml).
ARG BASE
FROM ${BASE}
USER root
RUN apt-get update && apt-get install -y --no-install-recommends libfaketime && ln -s /usr/lib/*/faketime/libfaketime.so.1 /libfaketime.so
USER 10001:10001
