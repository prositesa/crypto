#!/bin/sh
# Brain liveness only: no network, account, vault, login or trading readiness.
set -eu
exec env -i PATH=/usr/local/bin:/usr/bin:/bin LANG=C.UTF-8 TZ=UTC PYTHONUTF8=1 HOME=/ \
    /usr/local/bin/python3 -I -B /usr/local/lib/trader-vps/supervisor_image.py --health-brain
