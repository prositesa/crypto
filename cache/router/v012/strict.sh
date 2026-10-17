#!/bin/bash
# StrictModes tests of trader-vps 0.1.2 against 0.1.1 under arm64 emulation (Git Bash on Windows).
# The router refused the key with "Authentication refused: bad ownership or modes for directory
# /etc/ssh". This reproduces that with throwaway images whose owners and modes are wrong in one
# more layer (broken/Dockerfile) and with volumes prepared with odd owners and modes, and shows
# that 0.1.1 refuses the key while 0.1.2 logs each repair and accepts it. Everything stays in
# .cache/router/v012; containers, volumes and the broken images are removed at the end (S99).
set -u
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")" || exit 2
D="/c/Program Files/Docker/Docker/resources/bin/docker.exe"
OLD=${OLD:-trader-vps:0.1.1}
NEW=${NEW:-trader-vps:0.1.2}
K=../test-keys
OUT=logs/strict-results.txt
CLOG=logs/strict-container-logs.txt
BLOG=logs/strict-build.log
: > "$OUT"; : > "$CLOG"; : > "$BLOG"
PASS=0; FAIL=0
rec() { printf '%s %s %s\n' "$1" "$2" "$3" | tee -a "$OUT"; if [ "$2" = PASS ]; then PASS=$((PASS+1)); else FAIL=$((FAIL+1)); fi; }
check() { local id=$1 text=$2; shift 3; if "$@" >/dev/null 2>&1; then rec "$id" PASS "$text"; else rec "$id" FAIL "$text"; fi; }
note() { printf '   %s\n' "$*" | tee -a "$OUT"; }
GOOD=$(cat $K/good_ed25519.pub)
PORT=2261
SSHO=(-p $PORT -o BatchMode=yes -o IdentitiesOnly=yes -o UserKnownHostsFile=/dev/null
      -o StrictHostKeyChecking=no -o ConnectTimeout=30 -o LogLevel=ERROR -i $K/good_ed25519)
login() { ssh "${SSHO[@]}" trader@127.0.0.1 "$@"; }
VOLS() { echo "--mount type=volume,src=sv-$1-home,dst=/home/trader,volume-nocopy --mount type=volume,src=sv-$1-data,dst=/data,volume-nocopy --mount type=volume,src=sv-$1-keys,dst=/etc/ssh/keys,volume-nocopy"; }
NOCAPS="--cap-drop CHOWN --cap-drop FOWNER --cap-drop DAC_OVERRIDE"
start() { # start NAME IMAGE VOLSET extra-args...
    local n=$1 img=$2 v=$3; shift 3
    "$D" rm -f -v "$n" >/dev/null 2>&1
    # shellcheck disable=SC2046
    "$D" run -d --name "$n" --platform linux/arm64 -p 127.0.0.1:$PORT:22 -e AUTHORIZED_KEY="$GOOD" $(VOLS "$v") "$@" "$img" >/dev/null
}
wait_ready() { # NAME [COUNT]
    local n=${2:-1} i
    for i in $(seq 1 60); do
        [ "$("$D" logs "$1" 2>&1 | grep -c 'Server listening on 0.0.0.0')" -ge "$n" ] && return 0
        [ "$("$D" inspect -f '{{.State.Running}}' "$1" 2>/dev/null)" = true ] || return 1
        sleep 2
    done
    return 1
}
dump() { { echo "===== docker logs $1 ($2)"; "$D" logs "$1" 2>&1; } >> "$CLOG"; }
stats() { "$D" exec "$1" stat -c '%n %u:%g %a' / /etc /etc/ssh /etc/ssh/authorized_keys /etc/ssh/authorized_keys/trader /run/sshd /home 2>/dev/null | tr '\n' ';'; }
build_broken() { # TAG BASE BREAK
    "$D" buildx build --builder desktop-linux --platform linux/arm64 --provenance=false --sbom=false --load \
        -t "$1" --build-arg BASE="$2" --build-arg BREAK="$3" --progress=plain broken >> "$BLOG" 2>&1
}
VOLS_BEFORE=$("$D" volume ls -q | sort)
IMGS=
# variant name -> the command that breaks the image
declare -A BREAK=(
    [router]='chown 65534:65534 /etc/ssh'
    [m777]='chmod 777 /etc/ssh'
    [m775]='chmod 775 /etc/ssh'
    [all]='chown 1000:1000 /etc; chmod 775 /etc; chown 65534:65534 /etc/ssh; chmod 2777 /etc/ssh; chown 1000:0 /etc/ssh/authorized_keys; chmod 757 /etc/ssh/authorized_keys; chmod 1777 /run/sshd; chown 65534:65534 /home; chmod 700 /home'
    [o777]='chown 65534:65534 /etc/ssh; chmod 777 /etc/ssh'
    [akother]='chown 65534:65534 /etc/ssh/authorized_keys'
)
for v in router m777 m775 all; do
    for ver in 0.1.1 0.1.2; do
        base=$OLD; [ $ver = 0.1.2 ] && base=$NEW
        build_broken "trader-vps-broken:$ver-$v" "$base" "${BREAK[$v]}"
        IMGS="$IMGS trader-vps-broken:$ver-$v"
    done
done
for v in o777 akother; do
    build_broken "trader-vps-broken:0.1.2-$v" "$NEW" "${BREAK[$v]}"
    IMGS="$IMGS trader-vps-broken:0.1.2-$v"
done
note "broken images:$IMGS"
for t in $IMGS; do note "$t: $("$D" run --rm --platform linux/arm64 --entrypoint /usr/bin/stat "$t" -c '%n %u:%g %a' / /etc /etc/ssh /etc/ssh/authorized_keys /run/sshd | tr '\n' ';')"; done
# has TEXT FIXED-STRING: 0 when TEXT contains the string (no shell quoting of TEXT involved)
has() { printf '%s' "$1" | grep -qF -- "$2"; }
yes_if() { if "$@"; then echo yes; else echo no; fi; }

# ============ S00: the plain 0.1.2 image: nothing to repair, the check is logged ===========
start s0 "$NEW" p0
wait_ready s0
check S00 "plain 0.1.2: no repair of the key path logged, the StrictModes check line is" -- sh -c "! '$D' logs s0 2>&1 | grep -Eq ': (/|/etc|/etc/ssh|/etc/ssh/authorized_keys): owner and mode set' && '$D' logs s0 2>&1 | grep -q 'key path checked for sshd (StrictModes)'"
dump s0 "$NEW plain"
"$D" rm -f -v s0 >/dev/null

# ============ S01-S08: broken root file system, 0.1.1 refuses, 0.1.2 repairs and accepts ======
# expected first directory that sshd refuses with 0.1.1, and the repairs 0.1.2 must log
declare -A REFUSED=([router]=/etc/ssh [m777]=/etc/ssh [m775]=/etc/ssh [all]=/etc/ssh/authorized_keys)
declare -A REPAIRS=(
    [router]='/etc/ssh: owner and mode set to 0:0 755 (were 65534:65534 755)'
    [m777]='/etc/ssh: owner and mode set to 0:0 755 (were 0:0 777)'
    [m775]='/etc/ssh: owner and mode set to 0:0 755 (were 0:0 775)'
    [all]='/etc: owner and mode set to 0:0 755 (were 1000:1000 775)|/etc/ssh: owner and mode set to 0:0 755 (were 65534:65534 2777)|/etc/ssh/authorized_keys: owner and mode set to 0:0 755 (were 1000:0 757)|/run/sshd: owner and mode set to 0:0 755 (were 0:0 1777)|/home: owner and mode set to 0:0 755 (were 65534:65534 700)'
)
i=0
for v in router m777 m775 all; do
    i=$((i+1))
    # 0.1.1: the key is written and accepted by the entrypoint, then refused by sshd
    start "so-$v" "trader-vps-broken:0.1.1-$v" "o-$v"
    wait_ready "so-$v"
    r=$(login whoami 2>&1 | tr '\n' ' ')
    sleep 1
    ar=$("$D" logs "so-$v" 2>&1 | grep 'Authentication refused' | head -1)
    note "0.1.1 $v: $(stats "so-$v")"
    check "S0${i}a" "0.1.1, $v (${BREAK[$v]}): the key is refused ($r)" -- sh -c "echo '$r' | grep -q 'Permission denied'"
    check "S0${i}b" "0.1.1, $v: sshd says what the router said ($ar)" -- sh -c "echo '$ar' | grep -qF 'Authentication refused: bad ownership or modes for directory ${REFUSED[$v]}'"
    dump "so-$v" "0.1.1 $v"
    "$D" rm -f -v "so-$v" >/dev/null
    # 0.1.2: every repair logged, the key accepted, the owners and modes right afterwards
    start "sn-$v" "trader-vps-broken:0.1.2-$v" "n-$v"
    wait_ready "sn-$v"
    w=$(login whoami 2>&1)
    lg=$("$D" logs "sn-$v" 2>&1)
    missing=
    IFS='|' read -r -a want <<< "${REPAIRS[$v]}"
    for line in "${want[@]}"; do printf '%s' "$lg" | grep -qF "trader-vps: $line" || missing="$missing [$line]"; done
    after=$(stats "sn-$v")
    note "0.1.2 $v repairs: $(printf '%s\n' "$lg" | grep 'owner and mode set' | sed 's/^trader-vps: //' | tr '\n' ';')"
    note "0.1.2 $v after: $after"
    check "S0${i}c" "0.1.2, $v: each repair logged with the old owner and mode${missing:+ (missing:$missing)}" -- test -z "$missing"
    check "S0${i}d" "0.1.2, $v: the key is accepted ($w)" -- test "$w" = trader
    re=no
    lg2=$("$D" logs "sn-$v" 2>&1)
    if [ "$after" = '/ 0:0 755;/etc 0:0 755;/etc/ssh 0:0 755;/etc/ssh/authorized_keys 0:0 755;/etc/ssh/authorized_keys/trader 0:0 644;/run/sshd 0:0 755;/home 0:0 755;' ] \
        && ! has "$lg2" 'Authentication refused' && has "$lg2" 'key path checked for sshd (StrictModes)'; then re=yes; fi
    check "S0${i}e" "0.1.2, $v: the whole path is root's, 755/644, and sshd refused nothing" -- test "$re" = yes
    if [ "$v" = router ]; then
        # on EVERY start: broken again inside the running container, then a restart
        "$D" exec sn-router sh -c 'chown 65534:65534 /etc/ssh && chmod 777 /etc/ssh && chown 1000:1000 /etc && chmod 775 /etc'
        "$D" restart sn-router >/dev/null
        wait_ready sn-router 2
        n=$("$D" logs sn-router 2>&1 | grep -c '/etc/ssh: owner and mode set to 0:0 755')
        again=$(login whoami 2>&1)
        check S05 "every start: /etc (1000 775) and /etc/ssh (65534 777) broken again are repaired on the restart (/etc/ssh repair lines: $n) and the key works ($again)" -- sh -c "[ '$n' = 2 ] && '$D' logs sn-router 2>&1 | grep -qF '/etc/ssh: owner and mode set to 0:0 755 (were 65534:65534 777)' && '$D' logs sn-router 2>&1 | grep -qF '/etc: owner and mode set to 0:0 755 (were 1000:1000 775)' && [ '$again' = trader ]"
    fi
    dump "sn-$v" "0.1.2 $v"
    "$D" rm -f -v "sn-$v" >/dev/null
done

# ============ S06: / itself at 777 (an image layer cannot carry the mode of /: the snapshot
# keeps / at 755, so / is changed by a wrapper just before the image's own PID 1 starts) =======
"$D" rm -f -v so-root >/dev/null 2>&1
# shellcheck disable=SC2046
"$D" run -d --name so-root --platform linux/arm64 -p 127.0.0.1:$PORT:22 -e AUTHORIZED_KEY="$GOOD" $(VOLS o-root) --entrypoint /bin/sh "$OLD" -c 'chmod 777 / && exec /usr/bin/tini -- /usr/local/sbin/trader-vps-entrypoint' >/dev/null
wait_ready so-root
r=$(login whoami 2>&1 | tr '\n' ' ')
sleep 1
ar=$("$D" logs so-root 2>&1 | grep 'Authentication refused' | head -1)
check S06a "0.1.1, / at 0:0 777: the key is refused ($r; $ar)" -- sh -c "echo '$r' | grep -q 'Permission denied' && echo '$ar' | grep -qx 'Authentication refused: bad ownership or modes for directory /'"
dump so-root "0.1.1 / 777"
"$D" rm -f -v so-root >/dev/null
# shellcheck disable=SC2046
"$D" run -d --name sn-root --platform linux/arm64 -p 127.0.0.1:$PORT:22 -e AUTHORIZED_KEY="$GOOD" $(VOLS n-root) --entrypoint /bin/sh "$NEW" -c 'chmod 777 / && exec /usr/local/sbin/trader-vps-entrypoint' >/dev/null
wait_ready sn-root
w=$(login whoami 2>&1)
rm6=$("$D" exec sn-root stat -c '%u:%g %a' /)
p1=$("$D" exec sn-root ps -o comm= -p 1)
r6=no
if has "$("$D" logs sn-root 2>&1)" 'trader-vps: /: owner and mode set to 0:0 755 (were 0:0 777)' && [ "$w" = trader ] && [ "$rm6" = '0:0 755' ]; then r6=yes; fi
check S06b "0.1.2, / at 0:0 777: the repair is logged, / is 0:0 755 ($rm6), the key is accepted ($w; PID 1 $p1)" -- test "$r6" = yes
dump sn-root "0.1.2 / 777"
"$D" rm -f -v sn-root >/dev/null

# ============ S10: volumes with odd owners and modes (as a mount from the router disk) ========
"$D" volume create sv-odd-keys >/dev/null; "$D" volume create sv-odd-home >/dev/null; "$D" volume create sv-odd-data >/dev/null
prep=$("$D" run --rm --platform linux/arm64 --entrypoint /bin/sh -v sv-odd-keys:/k -v sv-odd-home:/h -v sv-odd-data:/d "$NEW" -c '
    set -e
    ssh-keygen -q -t ed25519 -N "" -C trader-vps -f /k/ssh_host_ed25519_key
    chown 1000:1000 /k /k/ssh_host_ed25519_key /k/ssh_host_ed25519_key.pub
    chmod 777 /k; chmod 644 /k/ssh_host_ed25519_key; chmod 666 /k/ssh_host_ed25519_key.pub
    chown 1000:1000 /h; chmod 750 /h
    chown 0:0 /d; chmod 777 /d
    ssh-keygen -l -f /k/ssh_host_ed25519_key.pub | cut -d" " -f2
    stat -c "%n %u:%g %a" /k /k/ssh_host_ed25519_key /k/ssh_host_ed25519_key.pub /h /d | tr "\n" ";"')
note "prepared volumes: $(printf '%s' "$prep" | tr '\n' ' ')"
prep_fp=$(printf '%s\n' "$prep" | head -1)
start s10 "$NEW" odd
wait_ready s10
lg=$("$D" logs s10 2>&1)
missing=
for line in '/etc/ssh/keys: owner and mode set to 0:0 700 (were 1000:1000 777)' \
            '/home/trader: owner and mode set to 1000:1000 700 (were 1000:1000 750)' \
            '/data: owner and mode set to 1000:1000 750 (were 0:0 777)' \
            '/etc/ssh/keys/ssh_host_ed25519_key: owner and mode set to 0:0 600 (were 1000:1000 644)'; do
    printf '%s' "$lg" | grep -qF "trader-vps: $line" || missing="$missing [$line]"
done
note "0.1.2 volume repairs: $(printf '%s\n' "$lg" | grep 'owner and mode set' | sed 's/^trader-vps: //' | tr '\n' ';')"
check S10 "odd volumes: each repair logged (keys dir, host key, home 750->700, data)${missing:+ (missing:$missing)}" -- test -z "$missing"
vs=$("$D" exec s10 stat -c '%n %u:%g %a' /etc/ssh/keys /etc/ssh/keys/ssh_host_ed25519_key /etc/ssh/keys/ssh_host_ed25519_key.pub /home/trader /data | tr '\n' ';')
check S11 "odd volumes: afterwards keys 0:0 700, host key 0:0 600, its .pub 0:0 644, home 1000:1000 700, data 1000:1000 750 ($vs)" -- test "$vs" = "/etc/ssh/keys 0:0 700;/etc/ssh/keys/ssh_host_ed25519_key 0:0 600;/etc/ssh/keys/ssh_host_ed25519_key.pub 0:0 644;/home/trader 1000:1000 700;/data 1000:1000 750;"
fp=$(printf '%s\n' "$lg" | grep 'SSH host key fingerprint' | awk '{print $7}')
r12=no
if [ -n "$prep_fp" ] && [ "$prep_fp" = "$fp" ] && ! has "$lg" 'created a new SSH host key'; then r12=yes; fi
check S12 "odd volumes: the existing host key is kept, not replaced ($prep_fp = $fp)" -- test "$r12" = yes
w=$(login whoami 2>&1)
check S13 "odd volumes: the key is accepted ($w)" -- test "$w" = trader
dump s10 "0.1.2 odd volumes"
"$D" rm -f -v s10 >/dev/null

# ============ S20-S22: what root cannot repair (the router: an owner outside the uid map) =====
# Simulated without CAP_CHOWN, CAP_FOWNER and CAP_DAC_OVERRIDE on volumes prepared by a
# normal start: root then cannot change /etc/ssh owned by 65534, as on the router where the
# owner is outside the uid map.
start s20p "$NEW" uf
wait_ready s20p
"$D" rm -f -v s20p >/dev/null
start s20 "trader-vps-broken:0.1.2-router" uf $NOCAPS
wait_ready s20
lg=$("$D" logs s20 2>&1)
note "log: $(printf '%s\n' "$lg" | grep -E 'WARNING: (the key path|sshd.s StrictModes|trader cannot)' | sed 's/^trader-vps: //' | tr '\n' ' ')"
w=$(login whoami 2>&1)
sc=$("$D" exec s20 sh -c 'tr "\0" " " < /proc/$(pgrep -x -o sshd)/cmdline')
r20=$(yes_if has "$lg" 'WARNING: the key path for sshd is not right: cannot give /etc/ssh to 0:0 (now 65534:65534 755): is CAP_CHOWN missing or the uid map short?')
check S20 "unrepairable /etc/ssh (65534 755, no CHOWN/FOWNER): the failed repair is logged with its reason" -- test "$r20" = yes
r21=no
if has "$lg" "sshd's StrictModes would refuse the key because of: /etc/ssh (65534:65534 755)." \
    && has "$lg" 'so this start runs sshd with StrictModes=no' && has "$sc" 'StrictModes=no'; then r21=yes; fi
check S21 "unrepairable but not writable by trader: StrictModes=no for this start, logged ($sc)" -- test "$r21" = yes
check S22 "and the key is accepted ($w)" -- test "$w" = trader
dump s20 "0.1.2 router, no CHOWN/FOWNER/DAC_OVERRIDE"
"$D" rm -f -v s20 >/dev/null
# unrepairable AND writable by trader (65534 777): StrictModes stays on, nobody can log in
start s23 "trader-vps-broken:0.1.2-o777" uf $NOCAPS
wait_ready s23
lg=$("$D" logs s23 2>&1)
r=$(login whoami 2>&1 | tr '\n' ' ')
sleep 1
sc=$("$D" exec s23 sh -c 'tr "\0" " " < /proc/$(pgrep -x -o sshd)/cmdline')
note "log: $(printf '%s\n' "$lg" | grep -E 'WARNING: (sshd.s StrictModes|StrictModes stays)' | sed 's/^trader-vps: //' | tr '\n' ' ')"
r23=no
if has "$lg" 'trader can write: /etc/ssh' && has "$lg" 'StrictModes stays on: NOBODY CAN LOG IN' \
    && ! has "$sc" StrictModes && has "$r" 'Permission denied' \
    && has "$("$D" logs s23 2>&1)" 'Authentication refused: bad ownership or modes for directory /etc/ssh'; then r23=yes; fi
check S23 "unrepairable and writable by trader (65534 777): StrictModes stays on, logged, key refused ($r)" -- test "$r23" = yes
dump s23 "0.1.2 o777, no CHOWN/FOWNER/DAC_OVERRIDE"
"$D" rm -f -v s23 >/dev/null
# the key directory itself cannot be written by root: the box still runs (no restart loop)
start s24 "trader-vps-broken:0.1.2-akother" uf $NOCAPS
wait_ready s24
lg=$("$D" logs s24 2>&1)
run=$("$D" inspect -f '{{.State.Running}}' s24)
note "log: $(printf '%s\n' "$lg" | grep -E 'WARNING: cannot write' | sed 's/^trader-vps: //')"
r24=no
if has "$lg" 'WARNING: cannot write /etc/ssh/authorized_keys/trader as root:root 644' \
    && has "$lg" 'NOBODY CAN LOG IN' && has "$lg" 'Server listening' && [ "$run" = true ]; then r24=yes; fi
check S24 "key directory not writable by root: warning 'cannot write ... NOBODY CAN LOG IN', sshd still listens, container runs ($run)" -- test "$r24" = yes
dump s24 "0.1.2 akother, no CHOWN/FOWNER/DAC_OVERRIDE"
"$D" rm -f -v s24 >/dev/null

# ============ cleanup ===========================================================================
for c in s0 s10 s20p s20 s23 s24 so-router so-m777 so-m775 so-all sn-router sn-m777 sn-m775 sn-all so-root sn-root; do "$D" rm -f -v "$c" >/dev/null 2>&1; done
for v in $("$D" volume ls -q | grep '^sv-'); do "$D" volume rm "$v" >/dev/null; done
for t in $IMGS; do "$D" rmi "$t" >/dev/null 2>&1; done
left_c=$("$D" ps -a --format '{{.Names}}' | grep -Ec '^(s[0-9]|so-|sn-)')
left_i=$("$D" images --format '{{.Repository}}' | grep -c '^trader-vps-broken$')
VOLS_AFTER=$("$D" volume ls -q | sort)
check S99 "containers, volumes and broken images removed (containers $left_c, images $left_i; volume list as before)" -- test "$left_c" = 0 -a "$left_i" = 0 -a "$VOLS_BEFORE" = "$VOLS_AFTER"
printf 'TOTAL PASS=%s FAIL=%s\n' "$PASS" "$FAIL" | tee -a "$OUT"
