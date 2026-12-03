#!/bin/sh
# Installed twice as root:root0700; no key is read by this shell.
set -eu
# No wrapper needs a key in its environment; the SafeBox owner reads its own input.
unset TRADER_VAULT_KEY TRADER_VAULT_KEY_NEXT
[ "$(id -u)" -eq 0 ] || { printf '%s\n' 'root wrapper required' >&2; exit 77; }
case ${0##*/} in
    trader-ctl) mode=--wrapper-ctl ;;
    trader-safebox) mode=--wrapper-safebox ;;
    trader-brain) mode=--brain-control ;;
    trader-vps-check-nokey) mode=--check-nokey ;;
    *) printf '%s\n' 'wrapper name refused' >&2; exit 78 ;;
esac
if [ -f /run/brain/role ] && [ "$mode" != --brain-control ]; then
    printf '%s\n' 'wrapper unavailable in brain role' >&2; exit 78
fi
exec env -i PATH=/usr/local/bin:/usr/bin:/bin LANG=C.UTF-8 TZ=UTC PYTHONUTF8=1 HOME=/ \
    /usr/local/bin/python3 -I -B /usr/local/lib/trader-vps/supervisor_image.py "$mode" "$@"
