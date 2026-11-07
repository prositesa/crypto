#!/bin/sh
# Builtins only before key copies/unsets; inherited export attributes are removed.
set +x
# Inspect names before vault transport or any external command. export's output
# stays inside shell memory; values are never evaluated, printed or sent onward.
ROLE=${ROLE-vps}
case $ROLE in vps | brain | sbox) ;; *) exit 78 ;; esac
if [ "$ROLE" = sbox ]; then
    # First native input: no key consumption, subprocess or mutable path precedes mountinfo.
    _sbox_mounts=0
    while IFS=' ' read -r _sbox_id _sbox_parent _sbox_dev _sbox_root _sbox_path _sbox_rest; do
        if [ "$_sbox_path" = /data/sb ]; then _sbox_mounts=$((_sbox_mounts + 1)); fi
    done < /proc/self/mountinfo
    # This observation never grants normal mode; the Root supervisor independently remeasures.
    unset _sbox_mounts _sbox_id _sbox_parent _sbox_dev _sbox_root _sbox_path _sbox_rest
    
exit 0
