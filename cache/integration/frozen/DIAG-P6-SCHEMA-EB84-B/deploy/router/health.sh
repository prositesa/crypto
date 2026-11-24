#!/bin/sh
# Liveness only: no internet, exchange, account, vault, login or trading readiness.
set -eu
if [ -f /run/brain/role ]; then
    exec env -i PATH=/usr/local/bin:/usr/bin:/bin LANG=C.UTF-8 TZ=UTC PYTHONUTF8=1 HOME=/ \
        /usr/local/bin/python3 -I -B /usr/local/lib/trader-vps/supervisor_image.py --health-brain
fi
exec env -i PATH=/usr/local/bin:/usr/bin:/bin LANG=C.UTF-8 TZ=UTC PYTHONUTF8=1 HOME=/ \
    /usr/local/bin/python3 -I -B /usr/local/lib/trader-vps/supervisor_image.py --health
