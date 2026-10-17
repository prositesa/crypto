# Throwaway probe image (never exported): trader-vps 0.1.1 plus Debian's dumb-init, only to
# measure the signal dispositions of each PID 1 candidate. Packages from deb.debian.org only.
FROM trader-vps:0.1.1
RUN set -eux; \
    export DEBIAN_FRONTEND=noninteractive; \
    apt-get update; \
    apt-get install -y --no-install-recommends dumb-init; \
    rm -rf /var/lib/apt/lists/*; \
    dpkg-query -W dumb-init tini
