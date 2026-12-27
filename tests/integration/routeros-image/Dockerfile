# The x86 install image is installation media, while the test harness boots a
# CHR virtual disk. Use the install media to verify the separately published
# container package, then boot a version-matched CHR disk like upstream does.
FROM alpine:3.24.4 AS package
ARG ROUTEROS_VERSION=7.25.3
RUN apk add --no-cache mtools unzip wget
WORKDIR /tmp/routeros
RUN wget -q "https://download.mikrotik.com/routeros/${ROUTEROS_VERSION}/install-image-${ROUTEROS_VERSION}.zip" \
      -O install-image.zip \
    && wget -q "https://download.mikrotik.com/routeros/${ROUTEROS_VERSION}/container-${ROUTEROS_VERSION}.npk" \
      -O container.npk \
    && unzip -p install-image.zip "install-image-${ROUTEROS_VERSION}.img" > install-image.img \
    && mcopy -i install-image.img ::14.npk install-image-container.npk \
    && cmp container.npk install-image-container.npk \
    && mkdir -p /out \
    && cp container.npk /out/container-${ROUTEROS_VERSION}.npk

FROM alpine:3.24.4
ARG ROUTEROS_VERSION=7.25.3
ARG UPSTREAM_COMMIT=d4208102de147be3c7f5b3a4529ab24d34f04c5a
ENV ROUTEROS_VERSION=${ROUTEROS_VERSION}
ENV ROUTEROS_IMAGE="chr-${ROUTEROS_VERSION}.vdi"
ENV ROUTEROS_PATH="https://cdn.mikrotik.com/routeros/${ROUTEROS_VERSION}/${ROUTEROS_IMAGE}.zip"
WORKDIR /routeros
RUN mkdir -p /routeros_source \
    && apk add --no-cache --update \
      netcat-openbsd qemu-x86_64 qemu-system-x86_64 \
      busybox-extras iproute2 iputils bridge-utils iptables jq bash python3 wget unzip
RUN wget -q "${ROUTEROS_PATH}" -O "/routeros_source/${ROUTEROS_IMAGE}.zip" \
    && unzip "/routeros_source/${ROUTEROS_IMAGE}.zip" -d /routeros_source \
    && rm "/routeros_source/${ROUTEROS_IMAGE}.zip" \
    && wget -q "https://github.com/EvilFreelancer/docker-routeros/archive/${UPSTREAM_COMMIT}.tar.gz" -O /tmp/upstream.tar.gz \
    && mkdir -p /tmp/upstream \
    && tar -xzf /tmp/upstream.tar.gz -C /tmp/upstream --strip-components=2 "docker-routeros-${UPSTREAM_COMMIT}/scripts" \
    && cp -R /tmp/upstream/. /routeros_source/ \
    && rm -rf /tmp/upstream /tmp/upstream.tar.gz
COPY --from=package /out/container-${ROUTEROS_VERSION}.npk /routeros_source/container-${ROUTEROS_VERSION}.npk
EXPOSE 5900 1194 1701 1723 1812/udp 1813/udp 21 22 23 443 4500/udp 50 500/udp 51 2021 2022 2023 2027 80 8080 8291 8728 8729 8900
ENTRYPOINT ["/routeros_source/entrypoint.sh"]
