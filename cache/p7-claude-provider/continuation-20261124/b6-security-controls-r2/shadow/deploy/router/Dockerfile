# trader-vps: a small private "VPS" in one container for the user's MikroTik router
# (CCR2116, RouterOS 7 container package, linux/arm64). Debian 13 (trixie) with Python 3.14,
# Node.js and npm, and an SSH server (public key only, one user: trader).
# The entrypoint is PID 1 itself (README.md, "PID 1"): it catches the stop signals with real
# handlers, collects orphans, stays sshd's parent, caps trader's processes and, on a stop,
# signals every process of the container and waits for them (README.md, "Stopping").
# The trading program and the AI command-line tools are NOT installed here: the user installs
# and logs in to the official Claude and ChatGPT CLIs himself later, as trader, into the
# persistent home. Nothing secret is baked in: the SSH host key is made on first start on the
# /etc/ssh/keys volume and the one authorized public key comes from AUTHORIZED_KEY at run time.
# Build and export commands: README.md in this folder.
#
# No "# syntax=" line on purpose: it would download a Dockerfile frontend image; the frontend
# built into the local BuildKit is used instead.

# python:3.14-slim-trixie (Python 3.14.8), pinned by the digest of its linux/arm64 manifest,
# read on 2026-10-15 (image index digest at that time:
# sha256:a2b82f3c48559aa0a8446d9af49826b6e2b2016f4cd2afabfe6013ec53729170).
FROM python:3.14-slim-trixie@sha256:7f47c8ffd4e70e88f7326b68e7df95109597ef66023a1052b7d1ec18390d2604

ENV TZ=UTC \
    LANG=C.UTF-8 \
    PYTHONUTF8=1

# One layer: packages from the official Debian mirror only, then the accounts and the paths.
# The host keys that the openssh-server package generates during installation are deleted in
# this same layer, so no private key ever exists in any layer of the image.
# systemd-standalone-sysusers satisfies the sysusers dependency of openssh-server without the
# whole systemd package (the entrypoint, not systemd, is PID 1). npm pulls Debian's own python3
# (3.13, /usr/bin) for node-gyp; "python3" on every PATH here is the image's 3.14
# (/usr/local/bin). tini is no longer used (0.1.2) but stays in this line on purpose: the line
# is unchanged since 0.1.0, so this layer and every package in it are the reviewed ones.
RUN set -eux; \
    export DEBIAN_FRONTEND=noninteractive; \
    apt-get update; \
    # Security updates published after the base image was built (2026-10-15: liblzma5).
    apt-get upgrade -y --no-install-recommends; \
    apt-get install -y --no-install-recommends \
        systemd-standalone-sysusers openssh-server tini nodejs npm ca-certificates tzdata \
        sqlite3 git curl procps less nano tmux; \
    rm -rf /var/lib/apt/lists/*; \
    rm -f /etc/ssh/ssh_host_*; \
    ln -sf /usr/share/zoneinfo/Etc/UTC /etc/localtime; \
    echo Etc/UTC > /etc/timezone; \
    # trader: uid and gid 1000, no password ("*" never matches; not "!", which sshd without
    # PAM treats as a locked account), no sudo (the package is not installed). root: locked.
    useradd --uid 1000 --user-group --create-home --shell /bin/bash trader; \
    usermod --password '*' trader; \
    passwd --lock root; \
    # No set-uid or set-gid program is left (su, passwd, mount, ssh-keysign, ...).
    find / -xdev -perm /6000 -type f -exec chmod a-s {} +; \
    install -d -m 0700 -o root -g root /etc/ssh/keys; \
    install -d -m 0755 -o root -g root /etc/ssh/authorized_keys /run/sshd; \
    install -d -m 0750 -o trader -g trader /data

# L9 identities: core also needs coresock to chgrp its actual native core.sock.
RUN set -eux; \
    chown 0:0 /data; chmod 0755 /data; \
    groupadd --gid 1001 core; groupadd --gid 1002 portal; groupadd --gid 1003 deploy; \
    groupadd --gid 1004 coresock; groupadd --gid 1005 supctl; \
    useradd --uid 1001 --gid 1001 --create-home --shell /usr/sbin/nologin core; \
    useradd --uid 1002 --gid 1002 --create-home --shell /usr/sbin/nologin portal; \
    useradd --uid 1003 --gid 1003 --create-home --shell /bin/sh deploy; \
    usermod --password '*' core; usermod --password '*' portal; usermod --password '*' deploy; \
    usermod --append --groups coresock core; usermod --append --groups coresock portal; \
    usermod --append --groups coresock,supctl deploy; \
    install -d -m 0755 -o root -g root /usr/local/lib/trader-vps /etc/trader; \
    install -d -m 0700 -o core -g core /home/core; \
    install -d -m 0700 -o portal -g portal /home/portal; \
    install -d -m 0700 -o deploy -g deploy /home/deploy

COPY --chmod=0644 supervisor.py supervisor_image.py /usr/local/lib/trader-vps/
# Original L10 namespace imports stay available under isolated Python -I.
RUN install -d -m 0755 -o root -g root /opt/trader \
    /usr/local/lib/python3.14/site-packages/deploy/router
COPY --chown=0:0 --chmod=0444 context-manifest.json /opt/trader/context-manifest.json
COPY --chown=0:0 --chmod=0644 trader_release.py release_manifest.py /usr/local/lib/trader-vps/
COPY --chown=0:0 --chmod=0644 trader_release.py release_manifest.py /usr/local/lib/python3.14/site-packages/deploy/router/
# B10 AMENDMENT6. Provider uid1108/runner1138 stay unassigned: that account was
# removed by the human on2026-10-23; the remaining uid identities never move.
RUN set -eux; \
    groupadd --gid 1110 brainrun; \
    groupadd --gid 1120 attestd; \
    useradd --uid 1120 --gid 1120 --home-dir /home/attestd --shell /usr/sbin/nologin attestd; \
    usermod --password '*' attestd; \
    usermod --append --groups brainrun attestd; \
    usermod --append --groups brainrun core; \
    install -d -m 0755 -o root -g root /home/ai /home/brn /opt/brain-sb; \
    install -d -m 0700 -o attestd -g attestd /home/attestd; \
    for row in claude:1101 agy:1102 codex:1103 grok:1104 copilot:1105 kimi:1106 vibe:1107 ollama:1109; do \
        name=${row%:*}; uid=${row#*:}; runner=$((uid + 30)); \
        groupadd --gid "$uid" "ai-$name"; \
        groupadd --gid "$runner" "brn-$name"; \
        useradd --uid "$uid" --gid "$uid" --home-dir "/home/ai/$name" --shell /usr/sbin/nologin "ai-$name"; \
        useradd --uid "$runner" --gid "$runner" --home-dir "/home/brn/$name" --shell /usr/sbin/nologin "brn-$name"; \
        usermod --password '*' "ai-$name"; usermod --password '*' "brn-$name"; \
        usermod --append --groups brainrun "ai-$name"; usermod --append --groups brainrun "brn-$name"; \
        install -d -m 0700 -o "$uid" -g "$uid" "/home/ai/$name"; \
        install -d -m 0700 -o "$runner" -g "$runner" "/home/brn/$name"; \
    done
COPY --chmod=0644 brain_spawn_helper.py brain_root_policy.py brain_release.py /usr/local/lib/trader-vps/
COPY --chmod=0644 brain_account_operations.py /usr/local/lib/trader-vps/
COPY --chmod=0644 portal_tls.py safebox_state.py safebox_tls.py safebox_web.py sbox_release.py sbox_tls_control.py /usr/local/lib/trader-vps/
# SI9 ADV-12 first-start key owners (sbgk 1011, bench 1210) and Root's init step-0 pin publication.
COPY --chmod=0644 adv12_keyowner.py adv12_pins.py /usr/local/lib/trader-vps/
COPY --chown=0:0 --chmod=0555 brain_account_homes.py brain_clock_probe.py /usr/local/lib/trader-vps/
COPY --chmod=0644 brain_startup.py brain_runtime_policy.py brain_startup_coordinator.py /usr/local/lib/trader-vps/
# B10 root CLI bundle installer; it loads brain_spawn_helper/brain_root_policy beside itself.
COPY --chmod=0644 brain_cli_install.py /usr/local/lib/trader-vps/
# The generated frozen context admits only the four hash-locked SafeBox wheels.
# Its lock stays audit DATA; the loader reads the signed release's own lock.
COPY --chmod=0444 safe-box-wheels/*.whl /opt/wheels/safebox/
# Immutable IMAGE bootstrap only: exact tracked SafeBox source, not an approved active slot.
COPY --chmod=0444 safe-box-wheels/safebox.lock /opt/wheels/safebox.lock
COPY --chmod=0444 sbox-bootstrap/trader_safebox_bootstrap-0-py3-none-any.whl /opt/bootstrap/trader_safebox_bootstrap-0-py3-none-any.whl
COPY --chmod=0444 sbox-bootstrap/source.json /opt/sbox-bootstrap/source.json
# Original frozen archive/manifest retained before installation; never rebuilt from a venv.
COPY --chown=0:0 --chmod=0444 sbox-bootstrap/release.tar sbox-bootstrap/MANIFEST.toml sbox-bootstrap/release.json /opt/sbox-bootstrap/
COPY --chown=0:0 --chmod=0444 core-builder-subsets.json /opt/sbox-bootstrap/core-builder-subsets.json
RUN set -eux; \
    groupadd --gid 1010 sbox; \
    useradd --uid 1010 --gid 1010 --home-dir / --no-create-home --shell /usr/sbin/nologin sbox; \
    usermod --password '*' sbox; \
    groupadd --gid 1011 sbgk; \
    useradd --uid 1011 --gid 1011 --home-dir / --no-create-home --shell /usr/sbin/nologin sbgk; \
    usermod --password '*' sbgk; \
    groupadd --gid 1012 sbweb; \
    useradd --uid 1012 --gid 1012 --home-dir / --no-create-home --shell /usr/sbin/nologin sbweb; \
    usermod --password '*' sbweb; \
    groupadd --gid 1210 bench; \
    useradd --uid 1210 --gid 1210 --home-dir / --no-create-home --shell /usr/sbin/nologin bench; \
    usermod --password '*' bench; \
    python3 -I -B -m venv --copies --without-pip /opt/sbox-bootstrap/venv; \
    python3 -I -B -m pip --python /opt/sbox-bootstrap/venv/bin/python install --isolated \
        --no-index --no-deps --no-compile --require-hashes --find-links=/opt/wheels/safebox \
        -r /opt/wheels/safebox.lock; \
    python3 -I -B -m pip --python /opt/sbox-bootstrap/venv/bin/python install --isolated \
        --no-index --no-deps --no-compile /opt/bootstrap/trader_safebox_bootstrap-0-py3-none-any.whl; \
    find /opt/sbox-bootstrap -type d -exec chmod 0555 {} +; \
    find /opt/sbox-bootstrap -type f -exec chmod 0444 {} +; \
    chmod 0555 /opt/sbox-bootstrap/venv/bin/python*
COPY --chmod=0644 bootstrap.example.toml /etc/trader/bootstrap.toml
COPY --chmod=0700 wrappers.sh /usr/local/sbin/trader-vault
COPY --chmod=0700 wrappers.sh /usr/local/sbin/trader-ctl
COPY --chmod=0700 wrappers.sh /usr/local/sbin/trader-brain
# SI9 explicit Root init (supplement 1c5aa56b C4): the same forwarding-only root wrapper.
COPY --chmod=0700 wrappers.sh /usr/local/sbin/trader-safebox
COPY --chmod=0755 health.sh /usr/local/bin/trader-vps-health
# PLAN 4.1 healthcheck-cmd of ROLE=sbox; health.sh dispatches to it from the IMAGE role record.
COPY --chmod=0755 sbox_health.py /usr/local/bin/trader-sbox-health
# L10 uses the original closed receiver; unavailable facts keep installation HELD.
COPY --chown=0:0 --chmod=0755 trader_release.py /usr/local/sbin/trader-release

COPY --chmod=0644 sshd_config /etc/ssh/sshd_config
COPY --chmod=0644 profile.sh /etc/profile.d/trader-vps.sh
COPY --chmod=0755 entrypoint.sh /usr/local/sbin/trader-vps-entrypoint

LABEL org.opencontainers.image.title="trader-vps" \
      org.opencontainers.image.version="0.2.1" \
      org.opencontainers.image.description="Private SSH box (Debian 13, Python 3.14, Node.js) for the MikroTik router" \
      org.opencontainers.image.base.name="docker.io/library/python:3.14-slim-trixie" \
      org.opencontainers.image.base.digest="sha256:7f47c8ffd4e70e88f7326b68e7df95109597ef66023a1052b7d1ec18390d2604"

EXPOSE 22
# Persistent paths (mount them from the nvme1 disk on the router):
#   /home/trader   the user's home: AI CLI logins, npm tools in ~/.local, shell history
#   /data          the program's data (empty until the program is deployed)
#   /etc/ssh/keys  the SSH host key, so the fingerprint never changes on an image update
VOLUME ["/home/trader", "/home/ai", "/home/brn", "/data", "/etc/ssh/keys"]

HEALTHCHECK --interval=10s --timeout=5s --retries=3 CMD ["/usr/local/bin/trader-vps-health"]

STOPSIGNAL SIGTERM
# The entrypoint is PID 1: RouterOS sends SIGKILL at once to a PID 1 that does not catch the
# stop signal (tini did not: it blocks signals). The entrypoint catches TERM, INT and QUIT,
# sends SIGTERM to every process, SIGKILL after 8 s, and collects every orphan that ends.
ENTRYPOINT ["/usr/local/sbin/trader-vps-entrypoint"]
