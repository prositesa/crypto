#!/bin/sh
# review2-rt: root inside the user namespace (outside 32768), PID 1 of the new pid namespace.
# Builds the container's mounts (proc, /dev, a new devpts, the three volumes) and execs the
# image's entrypoint chrooted into the root file system, so the entrypoint is PID 1.
set -eu
R=$SIMROOT
V=$SIMVOL
mount --make-rprivate /
mount -t proc -o nosuid,nodev,noexec proc "$R/proc"
mount --rbind /dev "$R/dev"
mount -t devpts -o newinstance,nosuid,noexec,ptmxmode=0666,mode=0620,gid=5 devpts "$R/dev/pts"
mount --bind "$V/home" "$R/home/trader"
mount --bind "$V/data" "$R/data"
mount --bind "$V/keys" "$R/etc/ssh/keys"
unset SIMROOT SIMVOL
cmd=${SIMCMD:-}; unset SIMCMD; SIMCMD=$cmd
# SIMCMD: the container command (default: the 0.1.2 entrypoint; 0.1.1 ran it under tini)
# shellcheck disable=SC2086
exec chroot "$R" ${SIMCMD:-/usr/local/sbin/trader-vps-entrypoint}
