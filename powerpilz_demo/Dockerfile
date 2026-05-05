ARG BUILD_FROM
FROM $BUILD_FROM

RUN apk add --no-cache bash

WORKDIR /app

COPY integration/ /app/integration/
COPY rootfs /

RUN chmod a+x \
    /etc/s6-overlay/s6-rc.d/init-integration/run \
    /etc/s6-overlay/s6-rc.d/idle/run
