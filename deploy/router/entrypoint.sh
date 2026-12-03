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
# Core is keyless (P6R-08, SI9 single key custody): the VPS and brain roles copy no key.
# A stray RouterOS key name is still dropped before any external command, so no child
# inherits it; trader-vps-check-nokey reports its PID1 presence (C-SB2).
unset TRADER_VAULT_KEY TRADER_VAULT_KEY_NEXT
env -i PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin HOME=/ \
    /usr/local/bin/python3 -I -B /usr/local/lib/trader-vps/supervisor_image.py \
    --prepare-role "$ROLE" 3<&- || exit 78
# trader-vps entrypoint (deploy/router/entrypoint.sh): PID 1 of the container, run as root.
# Since 0.1.2 this shell IS PID 1 (no tini): RouterOS kills a container at once with SIGKILL
# when PID 1 does not CATCH the stop signal ("signal 15 (Terminated) not caught, kill
# immediately"), and tini only blocks signals and waits for them, so the stop below never ran.
# The traps below are real signal handlers (SigCgt of /proc/1/status shows HUP, INT, QUIT,
# TERM and CHLD), and PID 1 also collects every orphan that ends: dash's "wait" and every
# foreground command wait for ANY child (waitpid -1), and this shell is always in one of them.
# A signal without a trap never reaches PID 1 (the kernel drops it), so it cannot end the box.
# 0. logs the root powers the container runtime gave it and warns about each one that is
#    missing (README.md, "Runtime requirements"),
# 1. prepares the persistent paths (an empty mount on the router is fine) and, on EVERY start,
#    gives the path that sshd checks before it reads the key (StrictModes) the right owners and
#    modes, logging each change (README.md, "On RouterOS"),
# 2. creates the SSH host key on first start and keeps it on the /etc/ssh/keys volume,
# 3. writes the ONE authorized public key from AUTHORIZED_KEY after strict validation,
# 4. starts the root supervisor under the retained process limit. It owns sshd, strips log
#    controls and reaps descendants. PID1 first gives its ordered stop35s, then uses the
#    retained all-process TERM/8s/KILL fallback; HUP reloads only the verified SSH child.
# The value of AUTHORIZED_KEY is never evaluated: it is only matched by case patterns, printed
# with printf '%s' and read from a file by ssh-keygen. It is never logged, only the reason.
# Info goes to stdout; refusals and errors go to stderr (sshd's own log too).
set -eu
umask 022
export LC_ALL=C
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export PATH

TRADER_UID=1000
HOME_DIR=/home/trader
DATA_DIR=/data
KEYS_DIR=/etc/ssh/keys
HOST_KEY=$KEYS_DIR/ssh_host_ed25519_key
AUTH_DIR=/etc/ssh/authorized_keys
AUTH_FILE=$AUTH_DIR/trader
WORK_DIR=/run/trader-vps
LOG_FIFO=$WORK_DIR/sshd-log
MAX_KEY_LENGTH=1024
# RLIMIT_NPROC of every SSH session: processes AND threads of trader's uid (a Node.js process
# has about 10 threads). Root, and so sshd, is exempt.
MAX_PROCESSES=4096
# Seconds between the stop signal and SIGKILL. RouterOS's stop-time must be longer (README).
STOP_GRACE=8
NL='
'
CR=$(printf '\r')

# A failed write to the log (a closed pipe) must never break the stop: PID 1 gets no SIGPIPE.
info() { printf 'trader-vps: %s\n' "$*" || :; }
warn() { printf 'trader-vps: WARNING: %s\n' "$*" >&2 || :; }
fail() { printf 'trader-vps: ERROR: %s\n' "$*" >&2 || :; exit 1; }
as_trader() { setpriv --reuid="$TRADER_UID" --regid="$TRADER_UID" --clear-groups -- "$@"; }

# --- the stop of the whole container (the traps are set before anything else runs) ---------
STOP_SIGNAL=
SSHD_PID=
SUPERVISOR_PID=
SUPERVISOR_GRACE=35
cap_eff=
has_cap() { [ -n "$cap_eff" ] && [ $(((0x$cap_eff >> $1) & 1)) -eq 1 ]; }
# signal_all SIGNAL: to every process except PID 1 (this shell). Without CAP_KILL (bit 5)
# root reaches only root's processes, so trader's processes are then signalled by trader.
signal_all() {
    kill -s "$1" -- -1 2>/dev/null || :
    if ! has_cap 5; then
        as_trader sh -c 'kill -s "$1" -- -1' sh "$1" 2>/dev/null || :
        for uid in 1001 1002 1003; do
            setpriv --reuid="$uid" --regid="$uid" --clear-groups -- \
                sh -c 'kill -s "$1" -- -1' sh "$1" 2>/dev/null || :
        done
    fi
}
on_stop() { # trap of TERM, INT and QUIT
    if [ -n "$STOP_SIGNAL" ]; then
        info "received SIG$1 again: already stopping"
        return 0
    fi
    STOP_SIGNAL=$1
    if [ "$ROLE" = vps ]; then
        # AUTOSTART data services (uid trader) get TERM at once, as under 0.1.2-autostart.1,
        # not only after the supervisor's ordered stop: RouterOS stop-time may be shorter.
        as_trader sh -c 'kill -s TERM -- -1' 2>/dev/null || :
    fi
    if [ -n "$SUPERVISOR_PID" ] && kill -0 "$SUPERVISOR_PID" 2>/dev/null; then
        info "received SIG$1: supervisor TERM, ordered grace $SUPERVISOR_GRACE s"
        kill -s TERM "$SUPERVISOR_PID" 2>/dev/null || :
        return 0
    fi
    info "received SIG$1: SIGTERM to every process, SIGKILL to what is left after $STOP_GRACE s"
    signal_all TERM
}
on_hup() {
    info "received SIGHUP: sshd re-reads its configuration"
    if [ -n "$SSHD_PID" ]; then
        kill -s HUP "$SSHD_PID" 2>/dev/null || :
    elif [ -n "$SUPERVISOR_PID" ]; then
        env -i PATH="$PATH" LANG=C.UTF-8 TZ=UTC PYTHONUTF8=1 HOME=/ \
            /usr/local/bin/python3 -I -B /usr/local/lib/trader-vps/supervisor_image.py --hup || :
    fi
}
trap 'on_stop TERM' TERM
trap 'on_stop INT' INT
trap 'on_stop QUIT' QUIT
trap 'on_hup' HUP
# others_left: 0 while a process other than PID 1 and this shell is left (a zombie counts
# until the next wait of this shell collects it, at most one "sleep 0.2" later)
others_left() {
    for p in /proc/[0-9]*; do
        case ${p#/proc/} in
            1 | "$$") ;;
            *) if [ -e "$p" ]; then return 0; fi ;;
        esac
    done
    return 1
}
# now_cs: NOW = uptime in hundredths of a second (/proc/uptime has exactly two decimals)
now_cs() {
    read -r up _ < /proc/uptime
    cs=${up#*.}
    NOW=$((${up%.*} * 100 + ${cs#0}))
}

# --- 0. root powers given by the container runtime (README.md, "Runtime requirements") ------
# bit:name of each capability that is needed; NET_BIND_SERVICE only when unprivileged ports
# start above 22. CAP_KILL is optional (see signal_all).
NEEDED_CAPS='0:CHOWN 3:FOWNER 6:SETGID 7:SETUID 10:NET_BIND_SERVICE 18:SYS_CHROOT 29:AUDIT_WRITE'
while read -r field value; do
    case $field in CapEff:) cap_eff=$value ;; esac
done < /proc/self/status
case $cap_eff in
    '' | *[!0-9a-f]*)
        cap_eff=
        warn "cannot read the capability set (CapEff) of the entrypoint" ;;
esac
# cat, not read: dash's read takes one byte per call and a sysctl file ends after the first one
port_start=$(cat /proc/sys/net/ipv4/ip_unprivileged_port_start 2>/dev/null) || port_start=
case $port_start in '' | *[!0-9]*) port_start=1024 ;; esac
map_in=? map_out=? map_count=?
read -r map_in map_out map_count < /proc/self/uid_map || :
info "root powers: CapEff ${cap_eff:-unknown}; uid map (inside outside count)" \
    "$map_in $map_out $map_count; unprivileged ports start at $port_start"
if [ -n "$cap_eff" ]; then
    for item in $NEEDED_CAPS; do
        name=${item#*:}
        if has_cap "${item%%:*}"; then continue; fi
        case $name in
            CHOWN | FOWNER) effect="an empty volume cannot be given to trader (first start)" ;;
            SETUID | SETGID | SYS_CHROOT) effect="every SSH login fails" ;;
            AUDIT_WRITE) effect="every SSH session with a terminal is closed at once" ;;
            *)
                if [ "$port_start" -le 22 ]; then continue; fi
                effect="sshd cannot listen on port 22 (unprivileged ports start at $port_start)" ;;
        esac
        warn "capability CAP_$name is missing: $effect"
    done
fi
if [ "$ROLE" = brain ]; then
    # The root helper must be able to own staging, switch uid/groups, drop its
    # children's bounding set and kill every descendant in an AI process group.
    for brain_cap in 0 3 5 6 7 8; do
        has_cap "$brain_cap" || { warn "brain root helper capability unavailable"; exit 78; }
    done
    unset brain_cap
fi
# uid_mapped UID: 0 when a line of the uid map covers UID
uid_mapped() {
    while read -r m_in _ m_count; do
        if [ "$1" -ge "$m_in" ] && [ "$1" -lt $((m_in + m_count)) ]; then return 0; fi
    done < /proc/self/uid_map
    return 1
}
sshd_uid=$(id -u sshd 2>/dev/null) || sshd_uid=
for uid in 0 $sshd_uid "$TRADER_UID" 1001 1002 1003; do
    uid_mapped "$uid" || warn "uid $uid (root, sshd or trader) is outside the uid map of the container"
done
if [ "$ROLE" = brain ]; then
    for uid in 1003 1101 1102 1103 1104 1105 1106 1107 1109 1120 1131 1132 1133 1134 1135 1136 1137 1139; do
        uid_mapped "$uid" || { warn "brain uid map incomplete"; exit 78; }
    done
fi
# mount_type DIR: prints the file system type when DIR is a mount point, nothing otherwise
mount_type() {
    m_found=
    while read -r _ m_dir m_type _; do
        case $m_dir in "$1") m_found=$m_type ;; esac
    done < /proc/self/mounts
    printf '%s' "$m_found"
}
if [ "$(mount_type /dev/pts)" != devpts ]; then
    warn "no devpts on /dev/pts: SSH sessions get no terminal (the interactive AI CLIs need one)"
fi

# --- 1. owners and modes: persistent paths and the path sshd checks (never recursive) -------
# set_owner_mode PATH UID:GID MODE: gives PATH (never a symbolic link) exactly this owner and
# mode, changing only what differs, and logs the change with the old values, so a start where
# everything is right needs neither CAP_CHOWN nor CAP_FOWNER. The mode is changed by the owner
# where possible: root before a chown to trader, trader on trader's own path, root after a
# chown to root. chmod gets a 5-digit mode, which also clears set-gid and sticky bits on a
# directory (GNU chmod keeps them with "755"). On failure: REASON says why, returns 1.
mode_now() { stat -c '%u:%g %a' "$1" 2>/dev/null; }
set_mode_as_owner() { # PATH MODE OWNER-UID:GID
    case $3 in
        "$TRADER_UID":*) as_trader chmod "00$2" "$1" 2>/dev/null ;;
        1001:* | 1002:* | 1003:*)
            mode_uid=${3%%:*}
            setpriv --reuid="$mode_uid" --regid="$mode_uid" --clear-groups -- \
                chmod "00$2" "$1" 2>/dev/null ;;
        *) chmod "00$2" "$1" 2>/dev/null ;;
    esac
}
set_owner_mode() {
    REASON=
    was=
    if [ -L "$1" ]; then REASON="$1 is a symbolic link"; return 1; fi
    was=$(mode_now "$1") || { REASON="cannot read the owner and mode of $1"; return 1; }
    if [ "$was" = "$2 $3" ]; then return 0; fi
    case ${was% *} in
        0:* | "$TRADER_UID":*)
            if [ "${was#* }" != "$3" ]; then set_mode_as_owner "$1" "$3" "${was% *}" || :; fi ;;
    esac
    if [ "${was% *}" != "$2" ] && ! chown "$2" "$1" 2>/dev/null; then
        REASON="cannot give $1 to $2 (now $(mode_now "$1"))"
        REASON="$REASON: is CAP_CHOWN missing or the uid map short?"
        return 1
    fi
    now=$(mode_now "$1") || now=
    if [ "${now#* }" != "$3" ]; then
        set_mode_as_owner "$1" "$3" "${now% *}" || chmod "00$3" "$1" 2>/dev/null || :
        now=$(mode_now "$1") || now=
    fi
    if [ "$now" != "$2 $3" ]; then
        REASON="cannot set mode $3 on $1 (now ${now:-unknown}, was $was): is CAP_FOWNER missing?"
        return 1
    fi
    info "$1: owner and mode set to $2 $3 (were $was)"
}
# The key path first (then trader can also reach the paths below that are repaired as trader).
# sshd (StrictModes) reads $AUTH_FILE only when the file and every directory above it up to /
# belong to root (or trader) and are not writable by group or others; otherwise:
# "Authentication refused: bad ownership or modes for directory ...". RouterOS builds the root
# file system itself, and on the router /etc/ssh came out wrong. Anything that cannot be
# repaired (an owner outside the uid map: the kernel shows it as the overflow uid, and even
# root here cannot change it) is decided on in step 3.
overflow_uid=$(cat /proc/sys/kernel/overflowuid 2>/dev/null) || overflow_uid=65534
for dir in / /etc /etc/ssh "$AUTH_DIR"; do
    if ! set_owner_mode "$dir" 0:0 755; then
        case ${was:-} in
            "$overflow_uid":*)
                REASON="$REASON (uid $overflow_uid is how the kernel shows an owner outside"
                REASON="$REASON the uid map of the container)" ;;
        esac
        warn "the key path for sshd is not right: $REASON"
    fi
done
# trader must be able to reach his home (sshd changes into it at every login)
set_owner_mode /home 0:0 755 || warn "trader may not reach $HOME_DIR: $REASON"
mkdir -p /run/sshd
set_owner_mode /run/sshd 0:0 755 || fail "$REASON"
for dir in "$HOME_DIR" "$DATA_DIR" "$KEYS_DIR"; do
    if [ -L "$dir" ]; then fail "$dir is a symbolic link; refusing to start"; fi
    mkdir -p "$dir"
    fs=$(mount_type "$dir")
    case $fs in
        '') warn "$dir is not a mount: its files are lost when the container is re-created" ;;
        vfat | msdos | exfat | ntfs | ntfs3 | fuseblk)
            warn "$dir is on $fs, which cannot keep owners and modes: use an ext4 disk" ;;
    esac
done
set_owner_mode "$KEYS_DIR" 0:0 700 || fail "$REASON"
# 700, not 750: the AI command-line tools keep their logins in the home
set_owner_mode "$HOME_DIR" "$TRADER_UID:$TRADER_UID" 700 || fail "$REASON"
set_owner_mode "$DATA_DIR" 0:0 755 || fail "$REASON"
# Refuse an unsafe Root control pathname before preparing any product data.
[ ! -L "$WORK_DIR" ] || fail "supervisor control path is a symbolic link"
# L9 persistent paths: nonrecursive owner repair, never copy existing user files.
if [ "$ROLE" = vps ]; then
for item in logs:0:1003:750 portal:1002:1002:700 releases:1003:1004:755 inbox:1003:1003:700; do
    old_ifs=$IFS; IFS=:; set -- $item; IFS=$old_ifs
    path=$DATA_DIR/$1
    if [ "$1" = logs ] && [ -L "$path" ]; then
        warn "persistent logs refused; supervisor output remains unpersisted"
        continue
    fi
    [ ! -L "$path" ] || fail "managed data path is a symbolic link"
    if [ "$1" = logs ]; then
        if ! mkdir -p "$path" || ! set_owner_mode "$path" "$2:$3" "$4"; then
            warn "persistent logs unavailable; supervisor output remains unpersisted"
        fi
    else
        mkdir -p "$path"
        set_owner_mode "$path" "$2:$3" "$4" || fail "$REASON"
    fi
done
if [ -d /run/trader-brain ]; then
    [ ! -L /run/trader-brain ] || fail "brain link path is a symbolic link"
    set_owner_mode /run/trader-brain 1001:1110 710 || fail "$REASON"
fi
else
    # Never create vault/Core/portal state here or recursively walk an AI home.
    for item in /home/ai:0:0:755 /home/brn:0:0:755 /home/attestd:1120:1120:700 \
        /data/bin:0:0:755 /data/releases:1003:1004:755 /data/inbox:1003:1003:700 \
        /data/brain:0:0:700 /data/brain/trust:0:0:700 \
        /data/brain/state:0:0:700 /data/brain/logs:0:0:700 \
        /run/brain:0:0:711 /run/brain/slots:0:1110:770; do
        old_ifs=$IFS; IFS=:; set -- $item; IFS=$old_ifs
        [ ! -L "$1" ] || fail "brain managed path is a symbolic link"
        mkdir -p "$1"
        set_owner_mode "$1" "$2:$3" "$4" || fail "$REASON"
    done
    for item in claude_cli:1101 agy_cli:1102 codex_cli:1103 grok_cli:1104 \
        copilot_cli:1105 kimi_cli:1106 vibe_cli:1107 ollama:1109; do
        brain_provider=${item%:*}; brain_provider=${brain_provider%_cli}
        brain_uid=${item##*:}; brain_runner=$((brain_uid + 30))
        for item in "/home/ai/$brain_provider:$brain_uid" "/home/brn/$brain_provider:$brain_runner"; do
            path=${item%:*}; uid=${item##*:}
            [ ! -L "$path" ] || fail "brain home is a symbolic link"
            mkdir -p "$path"
            set_owner_mode "$path" "$uid:$uid" 700 || fail "$REASON"
        done
    done
    unset brain_provider brain_uid brain_runner
    # The shared image's vps root wrapper is absent from a running brain.
    rm -f /usr/local/sbin/trader-ctl
fi

# First start on an empty home: copy the Debian skeleton files AS trader, so a link planted in
# the home can never make root write outside it. The check runs as trader too: root may lack
# the power to look into trader's 700 home (no CAP_DAC_OVERRIDE).
if [ "$ROLE" = vps ] && ! as_trader test -e "$HOME_DIR/.profile" && ! as_trader test -L "$HOME_DIR/.profile"; then
    as_trader cp -R -n /etc/skel/. "$HOME_DIR/" || warn "could not copy the skeleton files to $HOME_DIR"
    info "prepared an empty $HOME_DIR (first start on this volume)"
fi

# --- 2. host key: made once, kept on the volume ----------------------------------------------
if [ ! -s "$HOST_KEY" ]; then
    rm -f "$HOST_KEY" "$HOST_KEY.pub"
    ssh-keygen -q -t ed25519 -N '' -C trader-vps -f "$HOST_KEY" || fail "cannot create $HOST_KEY"
    info "created a new SSH host key in $KEYS_DIR (first start on this volume)"
fi
set_owner_mode "$HOST_KEY" 0:0 600 || fail "$REASON"
rm -f "$HOST_KEY.pub"
ssh-keygen -y -f "$HOST_KEY" > "$HOST_KEY.pub" || fail "$HOST_KEY is not a readable private key"
set_owner_mode "$HOST_KEY.pub" 0:0 644 || fail "$REASON"
host_fp=$(ssh-keygen -l -f "$HOST_KEY.pub") || fail "cannot read the host key fingerprint"
info "SSH host key fingerprint: $host_fp"

# --- 3. the one authorized key ---------------------------------------------------------------
# validate_key VALUE: on success sets KEY_LINE (the line to write) and KEY_FP; on failure sets
# REASON and returns 1. Nothing is written to $AUTH_DIR here.
validate_key() {
    key=$1
    REASON=
    if [ "${#key}" -gt "$MAX_KEY_LENGTH" ]; then
        REASON="it is longer than $MAX_KEY_LENGTH characters"; return 1
    fi
    case $key in
        *"$NL"* | *"$CR"*)
            REASON="it contains a line break (exactly one key line is allowed)"; return 1 ;;
        *[!A-Za-z0-9+/=@._:\ -]*)
            REASON="it contains a character other than letters, digits, space and + / = @ . _ : -"
            REASON="$REASON (quotes, commas, tabs and shell metacharacters are not allowed)"
            return 1 ;;
    esac
    set -f
    old_ifs=$IFS
    IFS=' '
    # shellcheck disable=SC2086  # splitting on spaces is intended; globbing is off
    set -- $key
    IFS=$old_ifs
    set +f
    [ "$#" -gt 0 ] || { REASON="it is blank"; return 1; }
    case $1 in
        ssh-ed25519) want=ED25519 ;;
        ecdsa-sha2-nistp256 | ecdsa-sha2-nistp384 | ecdsa-sha2-nistp521) want=ECDSA ;;
        ssh-rsa | ssh-dss | rsa-sha2-*)
            REASON="RSA and DSA keys are not accepted (use ssh-ed25519 or ecdsa)"; return 1 ;;
        *)
            REASON="the first word is not ssh-ed25519 or ecdsa-sha2-nistp256/384/521"
            REASON="$REASON (options before the key are not allowed)"; return 1 ;;
    esac
    if [ "$#" -lt 2 ] || [ "$#" -gt 3 ]; then
        REASON="it has $# words; expected the key type, the key data and an optional comment"
        REASON="$REASON (one key only)"; return 1
    fi
    case $2 in
        *[!A-Za-z0-9+/=]* | *=*[!=]* | =*)
            REASON="the key data is not base64"; return 1 ;;
    esac
    KEY_LINE="$*"
    candidate=$WORK_DIR/candidate.pub
    printf '%s\n' "$KEY_LINE" > "$candidate"
    if ! KEY_FP=$(ssh-keygen -l -f "$candidate" 2>/dev/null); then
        rm -f "$candidate"
        REASON="ssh-keygen cannot read it as a $1 public key (damaged data or a type mismatch)"
        return 1
    fi
    rm -f "$candidate"
    case $KEY_FP in
        *"$NL"*) REASON="ssh-keygen found more than one key"; return 1 ;;
        *"($want)") ;;
        *) REASON="the key data is not a $1 key"; return 1 ;;
    esac
    return 0
}
# path_up PATH: UP = the directory above PATH (/ stays /)
path_up() { UP=${1%/*}; [ -n "$UP" ] || UP=/; }
# strict_refusals FILE: prints each element of FILE's path, the file first, that sshd's
# StrictModes refuses (owner neither root nor trader, or writable by group or others)
strict_refusals() {
    sr_path=$1
    sr_out=
    while :; do
        if sr_st=$(stat -c '%u %a' "$sr_path" 2>/dev/null); then
            case ${sr_st% *} in
                0 | "$TRADER_UID") sr_owner_ok=yes ;;
                *) sr_owner_ok=no ;;
            esac
            if [ "$sr_owner_ok" = no ] || [ $((0${sr_st#* } & 022)) -ne 0 ]; then
                sr_out="$sr_out $sr_path (${sr_st% *}:$(stat -c '%g %a' "$sr_path"))"
            fi
        else
            sr_out="$sr_out $sr_path (unreadable)"
        fi
        if [ "$sr_path" = / ]; then break; fi
        path_up "$sr_path"
        sr_path=$UP
    done
    printf '%s' "${sr_out# }"
}
# trader_writable FILE: prints each element of FILE's path, the file first, that trader can write
trader_writable() {
    tw_path=$1
    tw_out=
    while :; do
        if as_trader test -w "$tw_path"; then tw_out="$tw_out $tw_path"; fi
        if [ "$tw_path" = / ]; then break; fi
        path_up "$tw_path"
        tw_path=$UP
    done
    printf '%s' "${tw_out# }"
}

# The variable is the only source of the key: a key from an earlier start never survives.
rm -f "$AUTH_FILE" || fail "cannot delete the key file of an earlier start ($AUTH_FILE)"
rm -rf "$WORK_DIR"
mkdir -m 700 "$WORK_DIR"
KEY_WRITTEN=
if [ -z "${AUTHORIZED_KEY:-}" ]; then
    warn "AUTHORIZED_KEY is not set: NOBODY CAN LOG IN over SSH."
    warn "Set it to one ssh-ed25519 or ecdsa public key line and restart the container."
elif validate_key "$AUTHORIZED_KEY"; then
    printf '%s\n' "$KEY_LINE" > "$WORK_DIR/trader"
    if install -m 644 -o root -g root "$WORK_DIR/trader" "$AUTH_FILE" \
        && set_owner_mode "$AUTH_FILE" 0:0 644; then
        KEY_WRITTEN=yes
        info "authorized key for trader: $KEY_FP"
    else
        rm -f "$AUTH_FILE" 2>/dev/null || :
        warn "cannot write $AUTH_FILE as root:root 644${REASON:+ ($REASON)}:" \
            "NOBODY CAN LOG IN over SSH."
    fi
else
    warn "AUTHORIZED_KEY refused: $REASON."
    warn "Nothing was written: NOBODY CAN LOG IN over SSH until a valid key is set."
fi
# Only a proved-unavailable overflow UID may use the historical RouterOS fallback.
fallback_uid_unavailable() {
    fu_rows=0
    case $overflow_uid in '' | *[!0-9]*) return 1 ;; esac
    [ "${#overflow_uid}" -le 10 ] && [ "$overflow_uid" -le 4294967295 ] || return 1
    [ -r "$1" ] || return 1
    while read -r fu_in fu_host fu_count fu_extra; do
        [ -z "$fu_extra" ] || return 1
        for fu_value in "$fu_in" "$fu_host" "$fu_count"; do
            case $fu_value in '' | *[!0-9]*) return 1 ;; esac
            [ "${#fu_value}" -le 10 ] && [ "$fu_value" -le 4294967295 ] || return 1
        done
        [ "$fu_count" -gt 0 ] || return 1
        if [ "$overflow_uid" -ge "$fu_in" ] && [ "$overflow_uid" -lt $((fu_in + fu_count)) ]; then
            return 1
        fi
        fu_rows=$((fu_rows + 1))
    done < "$1"
    [ "$fu_rows" -gt 0 ]
}
auth_fallback_element() {
    [ ! -L "$1" ] || return 1
    case $3 in
        file) [ -f "$1" ] || return 1 ;;
        dir) [ -d "$1" ] || return 1 ;;
        *) return 1 ;;
    esac
    ae_meta=$(stat -c '%u %a' "$1" 2>/dev/null) || return 1
    [ $((0${ae_meta#* } & 022)) -eq 0 ] || return 1
    case ${ae_meta% *} in
        0) return 0 ;;
        "$overflow_uid") [ "$3" = dir ] && fallback_uid_unavailable "$2" ;;
        *) return 1 ;;
    esac
}
auth_fallback_path_safe() {
    ap_path=$1
    ap_kind=file
    while :; do
        auth_fallback_element "$ap_path" "$2" "$ap_kind" || return 1
        [ "$ap_path" != / ] || return 0
        path_up "$ap_path"; ap_path=$UP; ap_kind=dir
    done
}

# Same strict public-key validator for deploy; no shell/forwarding is granted.
DEPLOY_AUTH_FILE=$AUTH_DIR/deploy
DEPLOY_KEY_WRITTEN=
rm -f "$DEPLOY_AUTH_FILE" || fail "cannot delete the previous deploy public key"
if [ -n "${DEPLOY_KEY:-}" ]; then
    if validate_key "$DEPLOY_KEY"; then
        printf '%s\n' "$KEY_LINE" > "$WORK_DIR/deploy"
        if install -m 644 -o root -g root "$WORK_DIR/deploy" "$DEPLOY_AUTH_FILE" \
            && set_owner_mode "$DEPLOY_AUTH_FILE" 0:0 644; then
            DEPLOY_KEY_WRITTEN=yes
            info "authorized key for deploy: $KEY_FP"
        else
            rm -f "$DEPLOY_AUTH_FILE" 2>/dev/null || :
            warn "deploy public key installation refused"
        fi
    else
        warn "DEPLOY_KEY refused: $REASON"
    fi
fi
unset DEPLOY_KEY
rm -rf "$WORK_DIR"
unset AUTHORIZED_KEY
# What sshd will decide about the key path. If step 1 could not repair it, sshd's StrictModes
# would refuse the key. That check exists so that nobody but root and the user can change the
# key file. New runtime identities must never own or write any auth ancestor. Only root
# ancestry and a proved-unavailable RouterOS overflow UID may use the logged fallback;
# ambiguous ownership, writable groups and mapped non-root owners keep StrictModes on.
SSHD_OPTS=
if [ -n "$KEY_WRITTEN" ]; then
    refused=$(strict_refusals "$AUTH_FILE")
    if [ -z "$refused" ]; then
        info "key path checked for sshd (StrictModes): $AUTH_FILE and every directory above" \
            "it belong to root and only root can write them"
    else
        writable=$(trader_writable "$AUTH_FILE")
        if [ -n "$DEPLOY_KEY_WRITTEN" ]; then
            for checked in "$AUTH_FILE" "$DEPLOY_AUTH_FILE"; do
                checked_path=$checked
                while :; do
                    if setpriv --reuid=1003 --regid=1003 --clear-groups -- test -w "$checked_path"; then
                        writable="$writable $checked_path"
                    fi
                    [ "$checked_path" != / ] || break
                    path_up "$checked_path"; checked_path=$UP
                done
            done
        fi
        if [ -z "$writable" ] && auth_fallback_path_safe "$AUTH_FILE" /proc/self/uid_map \
            && { [ -z "$DEPLOY_KEY_WRITTEN" ] \
                || auth_fallback_path_safe "$DEPLOY_AUTH_FILE" /proc/self/uid_map; }; then
            SSHD_OPTS='-o StrictModes=no'
            warn "sshd's StrictModes would refuse the key because of: $refused."
            warn "trader cannot write $AUTH_FILE or any directory above it (checked as trader)," \
                "all runtime roles are excluded by owner/mode/UID-map checks; StrictModes=no."
        else
            warn "sshd's StrictModes will refuse the key because of: $refused;" \
                "trader can write: $writable."
            warn "StrictModes stays on: NOBODY CAN LOG IN over SSH until those owners and modes" \
                "are right."
        fi
    fi
fi

# --- 4. root supervisor, while this retained dash remains PID1 ---------------------------
# The brain command-line allowlist overrides the shared file's AllowUsers.
if [ "$ROLE" = brain ]; then SSHD_OPTS='-o AllowUsers=deploy'; fi
# shellcheck disable=SC2086  # Fixed, image-owned options only.
if ! sshd_test=$(/usr/sbin/sshd -t $SSHD_OPTS 2>&1); then
    printf '%s\n' "$sshd_test" | sed 's/\r$//' >&2 || :
    fail "the sshd configuration test failed"
fi
if [ -n "$STOP_SIGNAL" ]; then
    info "stopped before supervisor started"
    exit 0
fi
ulimit -p "$MAX_PROCESSES"
mkdir -m 750 "$WORK_DIR"
set_owner_mode "$WORK_DIR" 0:1005 750 || fail "$REASON"
# Product preparation is best-effort only after the actual Root control exists.
if [ "$ROLE" = vps ]; then
# Core is keyless (P6R-08): no /data/vault is ever created; trader-vps-check-nokey needs it absent.
for name in state backups; do
    path=$DATA_DIR/$name
    if [ -L "$path" ]; then
        warn "product data path refused; product stays HELD"
        continue
    fi
    if ! mkdir -p "$path" || ! set_owner_mode "$path" 1001:1001 700; then
        warn "product data preparation unavailable; product stays HELD"
    fi
done
for name in core core-logs; do
    path=$DATA_DIR/state/$name
    if [ -L "$DATA_DIR/state" ] || [ -L "$path" ]; then
        warn "managed core path refused; product stays HELD"
        continue
    fi
    if ! mkdir -p "$path" || ! set_owner_mode "$path" 1001:1001 700; then
        warn "managed core preparation unavailable; product stays HELD"
    fi
done
if [ -L /run/trader-core ]; then
    warn "core run path refused; product stays HELD"
elif ! mkdir -p /run/trader-core || ! set_owner_mode /run/trader-core 1001:1004 750; then
    warn "core run preparation unavailable; product stays HELD"
fi
fi
if [ "$ROLE" = brain ]; then
    printf '%s\n' brain > /run/brain/role
    chmod 0600 /run/brain/role
fi
supervisor_option=
[ -z "$SSHD_OPTS" ] || supervisor_option=--strict-modes-no
info "starting supervised SSH; Core only from an activated release, portal HELD"
# Core is keyless: the VPS supervisor gets no key descriptor (fd 3 stays closed).
# shellcheck disable=SC2086  # One fixed, non-secret option or empty.
if [ "$ROLE" = brain ]; then
    env --default-signal=INT,QUIT -i PATH="$PATH" LANG=C.UTF-8 TZ=UTC PYTHONUTF8=1 HOME=/ \
        /usr/local/bin/python3 -I -B /usr/local/lib/trader-vps/supervisor_image.py --serve-brain &
else
env --default-signal=INT,QUIT -i PATH="$PATH" LANG=C.UTF-8 TZ=UTC PYTHONUTF8=1 HOME=/ \
    /usr/local/bin/python3 -I -B /usr/local/lib/trader-vps/supervisor_image.py \
    --serve $supervisor_option 3<&- &
fi
SUPERVISOR_PID=$!
# AUTOSTART-SERVICES-20261123 in the P6 image (P6R-08): the reviewed hook of
# deploy/router/autostart-services.sh, byte for byte, after the supervised SSH child starts.
# The recorder, public-market, history, venues, liquidations, Deribit and mirror services
# start from the persistent /data as in 0.1.2-autostart.1. /data is root:root 0755 here (L9),
# so Root creates only an ABSENT boot log, as a regular trader 0600 file (no link is
# followed: only Root can write /data); the hook still opens it only after dropping to trader.
autostart_services() {
# shellcheck shell=sh
# AUTOSTART-SERVICES-20261123: this block is inserted after sshd starts in the
# pinned 0.1.2 entrypoint. Drop privileges before opening trader-owned paths,
# including the log. A missing or failed service must not block SSH or shutdown.
if [ -z "$STOP_SIGNAL" ]; then
    # shellcheck disable=SC2016 -- Expansion belongs to the privilege-dropped shell.
    as_trader env --default-signal=INT,QUIT /bin/sh -c '
        umask 077
        exec >>/data/boot.log 2>&1
        printf "%s\n" "starting recorder and history services as trader"
        for service in /data/recorder/start-recorder.sh /data/archive/start-venues.sh; do
            (
                if [ ! -x "$service" ]; then
                    printf "service unavailable: %s\n" "$service"
                elif "$service"; then
                    printf "service start returned: %s\n" "$service"
                else
                    service_rc=$?
                    printf "service start failed (%s): %s\n" "$service_rc" "$service"
                fi
            ) &
        done
        wait
    ' &
fi
}
if [ "$ROLE" = vps ]; then
    if [ ! -e "$DATA_DIR/boot.log" ] && [ ! -L "$DATA_DIR/boot.log" ]; then
        install -m 600 -o "$TRADER_UID" -g "$TRADER_UID" /dev/null "$DATA_DIR/boot.log" \
            || warn "AUTOSTART boot log unavailable"
    fi
    autostart_services
fi
supervisor_rc=
while [ -z "$STOP_SIGNAL" ]; do
    if wait "$SUPERVISOR_PID"; then supervisor_rc=0; else supervisor_rc=$?; fi
    kill -0 "$SUPERVISOR_PID" 2>/dev/null || break
done
if [ -n "$STOP_SIGNAL" ]; then
    now_cs
    supervisor_deadline=$((NOW + SUPERVISOR_GRACE * 100))
    while kill -0 "$SUPERVISOR_PID" 2>/dev/null; do
        now_cs
        [ "$NOW" -lt "$supervisor_deadline" ] || break
        sleep 0.2
    done
    # Retained0.1.2 fallback follows only after the supervisor's35s allowance.
    signal_all TERM
fi
sshd_rc=$supervisor_rc
exit_code=0
if [ -z "$STOP_SIGNAL" ]; then
    warn "supervisor ended on its own (exit status $sshd_rc): stopping the container"
    STOP_SIGNAL=none
    exit_code=1
    signal_all TERM
fi
now_cs
deadline=$((NOW + STOP_GRACE * 100))
while others_left; do
    now_cs
    if [ "$NOW" -ge "$deadline" ]; then break; fi
    sleep 0.2
done
if others_left; then
    left=
    for p in /proc/[0-9]*; do
        case ${p#/proc/} in 1 | "$$") continue ;; esac
        read -r comm 2>/dev/null < "$p/comm" || continue
        left="$left ${p#/proc/}:$comm"
    done
    warn "still running after $STOP_GRACE s, now killed (pid:name):$left"
    signal_all KILL
fi
info "stopped (signal: $STOP_SIGNAL)"
exit "$exit_code"
