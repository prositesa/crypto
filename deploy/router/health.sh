#!/bin/sh
# Liveness only: no internet, exchange, account, vault, login or trading readiness.
set -eu
if [ -f /run/brain/role ]; then
    exec env -i PATH=/usr/local/bin:/usr/bin:/bin LANG=C.UTF-8 TZ=UTC PYTHONUTF8=1 HOME=/ \
        /usr/local/bin/python3 -I -B /usr/local/lib/trader-vps/supervisor_image.py --health-brain
fi
# ROLE=sbox: the root-only IMAGE role record (supervisor_image --prepare-role, role.json 0600
# in /run/trader-image-control 0700, canonical sorted JSON) selects the SafeBox status word.
# trader-sbox-health is the same RouterOS healthcheck-cmd (PLAN 4.1); it never claims READY.
image_role=/run/trader-image-control/role.json
if [ -f "$image_role" ] && [ ! -L "$image_role" ] &&
    IFS= read -r image_record 2>/dev/null < "$image_role"; then
    case $image_record in
        '{"boot_id":"'*'","format":"trader.image-role.v1","generation":"'*',"role":"sbox","stage":"'*'}')
            exec env -i PATH=/usr/local/bin:/usr/bin:/bin LANG=C.UTF-8 TZ=UTC PYTHONUTF8=1 HOME=/ \
                /usr/local/bin/trader-sbox-health ;;
    esac
fi
exec env -i PATH=/usr/local/bin:/usr/bin:/bin LANG=C.UTF-8 TZ=UTC PYTHONUTF8=1 HOME=/ \
    /usr/local/bin/python3 -I -B /usr/local/lib/trader-vps/supervisor_image.py --health
