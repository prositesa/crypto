#!/bin/sh
# Installed twice as root:root0700; no key is read by this shell.
set -eu
[ "$(id -u)" -eq 0 ] || { printf '%s\n' 'root wrapper required' >&2; exit 77; }
case ${0##*/} in
    trader-vault) mode=--wrapper-vault ;;
    trader-ctl) mode=--wrapper-ctl ;;
    *) printf '%s\n' 'wrapper name refused' >&2; exit 78 ;;
esac
exec env -i PATH=/usr/local/bin:/usr/bin:/bin LANG=C.UTF-8 TZ=UTC PYTHONUTF8=1 HOME=/ \
    /usr/local/bin/python3 -I -B /usr/local/lib/trader-vps/supervisor_image.py "$mode" "$@"
