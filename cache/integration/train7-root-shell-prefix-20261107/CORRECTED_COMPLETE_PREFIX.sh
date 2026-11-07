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
    unset _trader_current _trader_next
    _trader_current=${TRADER_VAULT_KEY-}
    _trader_next=${TRADER_VAULT_KEY_NEXT-}
    unset TRADER_VAULT_KEY TRADER_VAULT_KEY_NEXT
    env -i PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin HOME=/ \
        /usr/local/bin/python3 -I -B /usr/local/lib/trader-vps/supervisor_image.py \
        --prepare-role sbox 3<&- || exit 78
    _sbox_nl='
'
    _sbox_cr=$(printf '\r')
    for _sbox_slot in current next; do
        case $_sbox_slot in current) _sbox_candidate=$_trader_current ;; next) _sbox_candidate=$_trader_next ;; esac
        case $_sbox_candidate in *"$_sbox_nl"* | *"$_sbox_cr"*) _sbox_candidate=invalid-key ;; esac
        if [ "${#_sbox_candidate}" -gt 55 ]; then _sbox_candidate=invalid-key; fi
        case $_sbox_slot in current) _trader_current=$_sbox_candidate ;; next) _trader_next=$_sbox_candidate ;; esac
    done
    unset _sbox_slot _sbox_candidate _sbox_nl _sbox_cr
    _sbox_pid=
    _sbox_stop() { [ -z "$_sbox_pid" ] || kill -TERM "$_sbox_pid" 2>/dev/null || :; }
    trap _sbox_stop HUP INT TERM QUIT
    env --default-signal=INT,QUIT -i PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
        LANG=C.UTF-8 TZ=UTC PYTHONUTF8=1 HOME=/ \
        /usr/local/bin/python3 -I -B /usr/local/lib/trader-vps/supervisor_image.py --serve-sbox \
        3<<SBOX_KEY_PAYLOAD &
current=${_trader_current}
next=${_trader_next}
SBOX_KEY_PAYLOAD
    _sbox_pid=$!
    unset _trader_current _trader_next
    while :; do
        if wait "$_sbox_pid"; then _sbox_rc=0; else _sbox_rc=$?; fi
        kill -0 "$_sbox_pid" 2>/dev/null || break
    done
    trap - HUP INT TERM QUIT
    exit "$_sbox_rc"
fi
if [ "$ROLE" = brain ]; then
    brain_old_ifs=$IFS
    IFS='
'
    set -f
    for brain_export in $(export -p); do
        brain_name=${brain_export#export }
        brain_name=${brain_name%%=*}
        case $brain_name in
            TRADER_VAULT_KEY* | AUTHORIZED_KEY | *_API_KEY | *_AUTH_TOKEN | *_OAUTH_TOKEN | \
            ANTHROPIC_* | OPENAI_* | CLAUDE_CODE_USE_* | GOOGLE_APPLICATION_CREDENTIALS | \
            GH_TOKEN | GITHUB_TOKEN | COPILOT_GITHUB_TOKEN | DBUS_SESSION_BUS_ADDRESS | \
            HTTP_PROXY | HTTPS_PROXY | ALL_PROXY | http_proxy | https_proxy | all_proxy | \
            NODE_OPTIONS | LD_PRELOAD | LD_LIBRARY_PATH | PYTHONPATH | SSH_AUTH_SOCK | DISPLAY | XDG_*)
                exit 78 ;;
        esac
    done
    set +f
    IFS=$brain_old_ifs
    unset brain_export brain_name brain_old_ifs
fi

exit 0
