#!/bin/sh
# One gate "container": its own mount namespace with /src (ro tree), /work, /scratch, /opt/venv copy.
# usage: job.sh NAME -- inner-args...
set -eu
NAME=$1; shift; [ "$1" = "--" ] && shift
J=/home/user/gate/jobs/$NAME
SRC=${GATE_SRC:-/home/user/crypto}
rm -rf "$J"; mkdir -p "$J/work/.cache/hypothesis" "$J/scratch" "$J/home"
cp -a /opt/venv "$J/venv"
chown -R 1000:1000 "$J"
U=$(getent passwd 1000 | cut -d: -f1)
exec unshare -m --propagation private sh -c '
  set -e
  J=$1; U=$2; SRC=$3; shift 3
  mkdir -p /src /work /scratch /home/tester
  mount --bind "$SRC" /src && mount -o remount,bind,ro /src
  mount --bind "$J/work" /work
  mount --bind "$J/scratch" /scratch
  mount --bind "$J/venv" /opt/venv
  mount --bind "$J/home" /home/tester
  cd /work
  exec setpriv --reuid=1000 --regid=1000 --init-groups env -i \
    PATH=/opt/venv/bin:/usr/local/bin:/usr/local/sbin:/usr/sbin:/usr/bin:/sbin:/bin HOME=/home/tester \
    /opt/venv/bin/python -I /src/scripts/linux_gate.py inner "$@"
' sh "$J" "$U" "$SRC" "$@"
