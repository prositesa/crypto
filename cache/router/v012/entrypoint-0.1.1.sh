#!/bin/sh
# trader-vps entrypoint (deploy/router/entrypoint.sh), run as root by tini (PID 1).
# 0. logs the root powers the container runtime gave it and warns about each one that is
#    missing (README.md, "Runtime requirements"),
# 1. prepares the persistent paths (an empty mount on the router is fine),
# 2. creates the SSH host key on first start and keeps it on the /etc/ssh/keys volume,
# 3. writes the ONE authorized public key from AUTHORIZED_KEY after strict validation,
# 4. starts sshd under a process limit and stays its parent: a stop signal (TERM, INT or QUIT)
#    becomes a SIGTERM to EVERY process of the container, which then have STOP_GRACE seconds
#    to end before the rest is killed; HUP makes sshd re-read its configuration.
# The value of AUTHORIZED_KEY is never evaluated: it is only matched by case patterns, printed
# with printf '%s' and read from a file by ssh-keygen. It is never logged, only the reason.
# Info goes to stdout; refusals and errors go to stderr.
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
MAX_KEY_LENGTH=1024
# RLIMIT_NPROC of every SSH session: processes AND threads of trader's uid (a Node.js process
# has about 10 threads). Root, and so sshd, is exempt.
MAX_PROCESSES=4096
# Seconds between the stop signal and SIGKILL. RouterOS's stop-time must be longer (README).
STOP_GRACE=8
NL='
'
CR=$(printf '\r')

info() { printf 'trader-vps: %s\n' "$*"; }
warn() { printf 'trader-vps: WARNING: %s\n' "$*" >&2; }
fail() { printf 'trader-vps: ERROR: %s\n' "$*" >&2; exit 1; }
as_trader() { setpriv --reuid="$TRADER_UID" --regid="$TRADER_UID" --clear-groups -- "$@"; }

# --- the stop of the whole container (the traps are set before anything else runs) ---------
STOP_SIGNAL=
SSHD_PID=
cap_eff=
has_cap() { [ -n "$cap_eff" ] && [ $(((0x$cap_eff >> $1) & 1)) -eq 1 ]; }
# signal_all SIGNAL: to every process except PID 1 and this shell. Without CAP_KILL (bit 5)
# root reaches only root's processes, so trader's processes are then signalled by trader.
signal_all() {
    kill -s "$1" -- -1 2>/dev/null || :
    if ! has_cap 5; then
        as_trader sh -c 'kill -s "$1" -- -1' sh "$1" 2>/dev/null || :
    fi
}
on_stop() { # trap of TERM, INT and QUIT
    if [ -n "$STOP_SIGNAL" ]; then
        info "received SIG$1 again: already stopping"
        return 0
    fi
    STOP_SIGNAL=$1
    info "received SIG$1: SIGTERM to every process, SIGKILL to what is left after $STOP_GRACE s"
    signal_all TERM
}
on_hup() {
    info "received SIGHUP: sshd re-reads its configuration"
    if [ -n "$SSHD_PID" ]; then kill -s HUP "$SSHD_PID" 2>/dev/null || :; fi
}
trap 'on_stop TERM' TERM
trap 'on_stop INT' INT
trap 'on_stop QUIT' QUIT
trap 'on_hup' HUP
# others_left: 0 while a process other than PID 1 and this shell is left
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
# uid_mapped UID: 0 when a line of the uid map covers UID
uid_mapped() {
    while read -r m_in _ m_count; do
        if [ "$1" -ge "$m_in" ] && [ "$1" -lt $((m_in + m_count)) ]; then return 0; fi
    done < /proc/self/uid_map
    return 1
}
sshd_uid=$(id -u sshd 2>/dev/null) || sshd_uid=
for uid in 0 $sshd_uid "$TRADER_UID"; do
    uid_mapped "$uid" || warn "uid $uid (root, sshd or trader) is outside the uid map of the container"
done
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

# --- 1. persistent paths: real directories, top level owned correctly (never recursive) -----
# fix_dir DIR UID:GID MODE: changes the mode or the owner of DIR only where they differ, so a
# later start needs neither CAP_FOWNER nor CAP_CHOWN. chmod runs before chown, while root still
# owns a new directory (an owner needs no CAP_FOWNER), or as trader on trader's directory.
fix_dir() {
    have=$(stat -c '%u:%g %a' "$1") || fail "cannot read the owner and mode of $1"
    if [ "$have" = "$2 $3" ]; then return 0; fi
    if [ "${have#* }" != "$3" ]; then
        if [ "${have% *}" = "$TRADER_UID:$TRADER_UID" ]; then
            as_trader chmod "$3" "$1"
        else
            chmod "$3" "$1"
        fi || fail "cannot set mode $3 on $1 (now $have): is CAP_FOWNER missing?"
    fi
    if [ "${have% *}" != "$2" ]; then
        chown "$2" "$1" \
            || fail "cannot give $1 to $2 (now $have): is CAP_CHOWN missing or the uid map short?"
    fi
    info "$1: owner and mode set to $2 $3 (were $have)"
}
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
fix_dir "$KEYS_DIR" 0:0 700
fix_dir "$HOME_DIR" "$TRADER_UID:$TRADER_UID" 750
fix_dir "$DATA_DIR" "$TRADER_UID:$TRADER_UID" 750
# First start on an empty home: copy the Debian skeleton files AS trader, so a link planted in
# the home can never make root write outside it. The check runs as trader too: root may lack
# the power to look into trader's 750 home (no CAP_DAC_OVERRIDE).
if ! as_trader test -e "$HOME_DIR/.profile" && ! as_trader test -L "$HOME_DIR/.profile"; then
    as_trader cp -R -n /etc/skel/. "$HOME_DIR/" || warn "could not copy the skeleton files to $HOME_DIR"
    info "prepared an empty $HOME_DIR (first start on this volume)"
fi

# --- 2. host key: made once, kept on the volume ----------------------------------------------
if [ ! -s "$HOST_KEY" ]; then
    rm -f "$HOST_KEY" "$HOST_KEY.pub"
    ssh-keygen -q -t ed25519 -N '' -C trader-vps -f "$HOST_KEY" || fail "cannot create $HOST_KEY"
    info "created a new SSH host key in $KEYS_DIR (first start on this volume)"
fi
chmod 600 "$HOST_KEY"
ssh-keygen -y -f "$HOST_KEY" > "$HOST_KEY.pub" || fail "$HOST_KEY is not a readable private key"
chmod 644 "$HOST_KEY.pub"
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

# The variable is the only source of the key: a key from an earlier start never survives.
rm -f "$AUTH_FILE"
rm -rf "$WORK_DIR"
mkdir -m 700 "$WORK_DIR"
if [ -z "${AUTHORIZED_KEY:-}" ]; then
    warn "AUTHORIZED_KEY is not set: NOBODY CAN LOG IN over SSH."
    warn "Set it to one ssh-ed25519 or ecdsa public key line and restart the container."
elif validate_key "$AUTHORIZED_KEY"; then
    printf '%s\n' "$KEY_LINE" > "$WORK_DIR/trader"
    install -m 644 -o root -g root "$WORK_DIR/trader" "$AUTH_FILE"
    info "authorized key for trader: $KEY_FP"
else
    warn "AUTHORIZED_KEY refused: $REASON."
    warn "Nothing was written: NOBODY CAN LOG IN over SSH until a valid key is set."
fi
rm -rf "$WORK_DIR"
unset AUTHORIZED_KEY

# --- 4. sshd, with this shell as its parent until the container stops ------------------------
mkdir -p /run/sshd && chmod 755 /run/sshd
/usr/sbin/sshd -t || fail "the sshd configuration test failed"
if [ -n "$STOP_SIGNAL" ]; then
    info "stopped before sshd started"
    exit 0
fi
# The process limit (dash spells RLIMIT_NPROC -p; bash calls it ulimit -u) is inherited by sshd
# and every session; trader cannot raise it. Memory is capped on the router (README).
ulimit -p "$MAX_PROCESSES"
info "starting sshd on port 22 (user trader, public key only, at most $MAX_PROCESSES processes)"
# env resets INT and QUIT, which a POSIX shell ignores in a background command, to the default.
env --default-signal=INT,QUIT /usr/sbin/sshd -D -e &
SSHD_PID=$!
sshd_rc=
while [ -z "$STOP_SIGNAL" ]; do
    # wait returns when sshd ends or when a trapped signal arrives (the trap has run then)
    if wait "$SSHD_PID"; then sshd_rc=0; else sshd_rc=$?; fi
    kill -0 "$SSHD_PID" 2>/dev/null || break
done
exit_code=0
if [ -z "$STOP_SIGNAL" ]; then
    warn "sshd ended on its own (exit status $sshd_rc): stopping the container"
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
