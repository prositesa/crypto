# Throwaway NATIVE (linux/amd64) probe image, never exported: Debian's own amd64 builds of dash,
# tini, dumb-init and sleep (with the glibc they need), taken from deb.debian.org packages in an
# arm64 stage, so that /proc/1/status shows the real dispositions (no qemu in between).
FROM --platform=linux/arm64 trader-vps-pid1-probe:0 AS debs
RUN set -eux; \
    export DEBIAN_FRONTEND=noninteractive; \
    dpkg --add-architecture amd64; \
    apt-get update; \
    mkdir -p /debs /x /rootfs/bin /rootfs/lib64 /rootfs/lib/x86_64-linux-gnu /rootfs/proc /rootfs/tmp; \
    cd /debs; \
    apt-get -o APT::Sandbox::User=root download dash:amd64 libc6:amd64 tini:amd64 dumb-init:amd64 coreutils:amd64; \
    for f in *.deb; do dpkg-deb -x "$f" /x; done; \
    ls -l /debs; \
    cp -L /x/usr/bin/dash /x/usr/bin/tini /x/usr/bin/tini-static /x/usr/bin/dumb-init /x/usr/bin/sleep /rootfs/bin/; \
    cp -L /x/usr/lib64/ld-linux-x86-64.so.2 /rootfs/lib64/; \
    cp -L /x/usr/lib/x86_64-linux-gnu/libc.so.6 /rootfs/lib/x86_64-linux-gnu/; \
    ln -s dash /rootfs/bin/sh; \
    chmod 1777 /rootfs/tmp; \
    rm -rf /var/lib/apt/lists/*
COPY --chmod=0755 probe.sh /rootfs/probe.sh
FROM scratch
COPY --from=debs /rootfs/ /
ENTRYPOINT ["/bin/dash", "/probe.sh"]
