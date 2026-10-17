#!/bin/sh
# review-sec harness: run validate_key from the installed entrypoint on each value in env V.
set -u
export LC_ALL=C
MAX_KEY_LENGTH=1024
NL='
'
CR=$(printf '\r')
WORK_DIR=/run/review-sec-fuzz
mkdir -p "$WORK_DIR"
eval "$(sed -n '/^validate_key() {/,/^}/p' /usr/local/sbin/trader-vps-entrypoint)"
if validate_key "$V"; then echo "ACCEPT line=[$KEY_LINE] fp=[$KEY_FP]"; else echo "REFUSE: $REASON"; fi
ls -A /tmp | grep -c pwn || true
