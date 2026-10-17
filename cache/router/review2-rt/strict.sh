#!/bin/bash
# review2-rt strict.sh: StrictModes self-healing. Owners and modes are broken at run time in
# the container (docker exec as root), then the container is restarted: the entrypoint must
# repair them, log the old values, and the key must work with StrictModes on.
source C:/Users/NSDAA/CRYPTO/.cache/router/review2-rt/lib.sh
OUT=$S/logs/strict-results.txt; CLOG=$S/logs/strict-container-logs.txt; : > "$OUT"; : > "$CLOG"
N=rv2rt-m
PATHS='/ /etc /etc/ssh /etc/ssh/authorized_keys /etc/ssh/authorized_keys/trader /etc/ssh/keys /etc/ssh/keys/ssh_host_ed25519_key /etc/ssh/keys/ssh_host_ed25519_key.pub /home /home/trader /data /run/sshd'
WANT='/ 0:0 755;/etc 0:0 755;/etc/ssh 0:0 755;/etc/ssh/authorized_keys 0:0 755;/etc/ssh/authorized_keys/trader 0:0 644;/etc/ssh/keys 0:0 700;/etc/ssh/keys/ssh_host_ed25519_key 0:0 600;/etc/ssh/keys/ssh_host_ed25519_key.pub 0:0 644;/home 0:0 755;/home/trader 1000:1000 700;/data 1000:1000 750;/run/sshd 0:0 755;'
stats() { "$D" exec $N sh -c "stat -c '%n %u:%g %a' $PATHS" | tr -d '\r' | tr '\n' ';'; }
last_section() { "$D" logs $N 2>&1 | awk '/trader-vps: root powers:/{buf=""} {buf=buf $0 "\n"} END{printf "%s", buf}'; }
fp0=
# case ID TEXT BREAK-COMMANDS EXPECTED-REPAIR-PATTERNS...
case_() {
    local id=$1 text=$2 brk=$3; shift 3
    "$D" exec $N sh -c "$brk" || note "$id: break command failed"
    local before; before=$("$D" exec $N sh -c "stat -c '%n %u:%g %a' $PATHS 2>&1" | tr -d '\r' | tr '\n' ';')
    local n0; n0=$(listening $N)
    "$D" restart $N >/dev/null
    if ! wait_ready $N $((n0 + 1)); then
        rec "$id" FAIL "$text: no sshd after the restart (exit $(exitcode $N))"
        note "$(last_section | grep -v '^Connection\|^Accepted\|^Postponed\|^User child\|^Starting\|^Received\|^Disconnected\|^Close' | tr '\n' '|')"
        return
    fi
    local sect; sect=$(last_section)
    local st; st=$(stats)
    local w; w=$(login whoami 2>&1)
    local fp; fp=$(echo "$sect" | sed -n 's/.*SSH host key fingerprint: //p')
    local miss=
    local p; for p in "$@"; do echo "$sect" | grep -qF -- "$p" || miss="$miss [$p]"; done
    local strictno; strictno=$(echo "$sect" | grep -c 'StrictModes=no')
    local checked; checked=$(echo "$sect" | grep -c 'key path checked for sshd')
    note "$id before: $before"
    note "$id repairs: $(echo "$sect" | grep 'owner and mode set\|WARNING' | sed 's/^trader-vps: //' | tr '\n' '|')"
    if [ "$w" = trader ] && [ "$st" = "$WANT" ] && [ -z "$miss" ] && [ "$strictno" = 0 ] && [ "$checked" = 1 ] && [ "$fp" = "$fp0" ]; then
        rec "$id" PASS "$text: repaired and logged, StrictModes on, login works, host key kept"
    else
        rec "$id" FAIL "$text: login='$w' strictno=$strictno checked=$checked fp=$fp missing:$miss modes-now: $st"
    fi
}
start $N m
wait_ready $N || note "not ready"
fp0=$("$D" logs $N 2>&1 | sed -n 's/.*SSH host key fingerprint: //p')
ok M00 "fresh start: modes as documented ($(stats))" test "$(stats)" = "$WANT"

case_ M01 "/etc/ssh 65534:65534 777 (the router's error, overflow uid)" \
    'chown 65534:65534 /etc/ssh && chmod 777 /etc/ssh' \
    '/etc/ssh: owner and mode set to 0:0 755 (were 65534:65534 777)'
case_ M02 "/etc/ssh/authorized_keys 1000:1000 2777" \
    'chown 1000:1000 /etc/ssh/authorized_keys && chmod 2777 /etc/ssh/authorized_keys' \
    '/etc/ssh/authorized_keys: owner and mode set to 0:0 755 (were 1000:1000 2777)'
case_ M03 "/ 1000:1000 777" \
    'chown 1000:1000 / && chmod 777 /' \
    '/: owner and mode set to 0:0 755 (were 1000:1000 777)'
case_ M04 "/etc 0:1000 775" \
    'chown 0:1000 /etc && chmod 775 /etc' \
    '/etc: owner and mode set to 0:0 755 (were 0:1000 775)'
case_ M05 "/etc/ssh 0:0 3755 (set-gid and sticky only)" \
    'chmod 3755 /etc/ssh' \
    '/etc/ssh: owner and mode set to 0:0 755 (were 0:0 3755)'
case_ M06 "/etc/ssh 0:0 757 (writable by others only)" \
    'chmod 757 /etc/ssh' \
    '/etc/ssh: owner and mode set to 0:0 755 (were 0:0 757)'
case_ M10 "/etc/ssh/keys mount point 1000:1000 777" \
    'chown 1000:1000 /etc/ssh/keys && chmod 777 /etc/ssh/keys' \
    '/etc/ssh/keys: owner and mode set to 0:0 700 (were 1000:1000 777)'
case_ M11 "/etc/ssh/keys mount point 0:0 1777 (sticky, like /tmp)" \
    'chmod 1777 /etc/ssh/keys' \
    '/etc/ssh/keys: owner and mode set to 0:0 700 (were 0:0 1777)'
case_ M12 "/etc/ssh/keys mount point 65534:65534 2770" \
    'chown 65534:65534 /etc/ssh/keys && chmod 2770 /etc/ssh/keys' \
    '/etc/ssh/keys: owner and mode set to 0:0 700 (were 65534:65534 2770)'
case_ M13 "/etc/ssh/keys mount point 0:0 000" \
    'chmod 000 /etc/ssh/keys' \
    '/etc/ssh/keys: owner and mode set to 0:0 700 (were 0:0 0)'
case_ M14 "/etc/ssh/keys mount point 0:0 755 (a fresh Docker or RouterOS directory)" \
    'chmod 755 /etc/ssh/keys' \
    '/etc/ssh/keys: owner and mode set to 0:0 700 (were 0:0 755)'
case_ M15 "host key 1000:1000 644 and its .pub 1000:0 666" \
    'chown 1000:1000 /etc/ssh/keys/ssh_host_ed25519_key && chmod 644 /etc/ssh/keys/ssh_host_ed25519_key && chown 1000:0 /etc/ssh/keys/ssh_host_ed25519_key.pub && chmod 666 /etc/ssh/keys/ssh_host_ed25519_key.pub' \
    '/etc/ssh/keys/ssh_host_ed25519_key: owner and mode set to 0:0 600 (were 1000:1000 644)'
case_ M20 "everything at once: / 1000 777, /etc 0:1000 775, /etc/ssh 65534 3777, authorized_keys 1000 2777, keys 1000 1777, host key 1000 644, /home 65534 700, /run/sshd 1777, home 0:0 777, data 0:0 777" \
    'chown 1000:1000 / && chmod 777 / && chown 0:1000 /etc && chmod 775 /etc && chown 65534:65534 /etc/ssh && chmod 3777 /etc/ssh && chown 1000:1000 /etc/ssh/authorized_keys && chmod 2777 /etc/ssh/authorized_keys && chown 1000:1000 /etc/ssh/keys && chmod 1777 /etc/ssh/keys && chown 1000:1000 /etc/ssh/keys/ssh_host_ed25519_key && chmod 644 /etc/ssh/keys/ssh_host_ed25519_key && chown 65534:65534 /home && chmod 700 /home && chmod 1777 /run/sshd && chown 0:0 /home/trader && chmod 777 /home/trader && chown 0:0 /data && chmod 777 /data' \
    '/: owner and mode set to 0:0 755 (were 1000:1000 777)' \
    '/etc: owner and mode set to 0:0 755 (were 0:1000 775)' \
    '/etc/ssh: owner and mode set to 0:0 755 (were 65534:65534 3777)' \
    '/etc/ssh/authorized_keys: owner and mode set to 0:0 755 (were 1000:1000 2777)' \
    '/home: owner and mode set to 0:0 755 (were 65534:65534 700)' \
    '/run/sshd: owner and mode set to 0:0 755 (were 0:0 1777)' \
    '/etc/ssh/keys: owner and mode set to 0:0 700 (were 1000:1000 1777)' \
    '/home/trader: owner and mode set to 1000:1000 700 (were 0:0 777)' \
    '/data: owner and mode set to 1000:1000 750 (were 0:0 777)'

# a missing key directory: is it re-created?
"$D" exec $N sh -c 'mv /etc/ssh/authorized_keys /root/authorized_keys-moved'
n0=$(listening $N); "$D" restart $N >/dev/null; wait_ready $N $((n0 + 1))
sect=$(last_section); w=$(login whoami 2>&1)
note "M30 log: $(echo "$sect" | grep 'WARNING\|authorized key\|key path' | sed 's/^trader-vps: //' | tr '\n' '|')"
ok M30 "/etc/ssh/authorized_keys moved away: re-created and the key works (login '$w')" test "$w" = trader
"$D" exec $N sh -c 'mkdir -p /etc/ssh/authorized_keys' 2>/dev/null
n0=$(listening $N); "$D" restart $N >/dev/null; wait_ready $N $((n0 + 1))

# the sshd -t failure path: the error lines reach the log without CR, the container exits 1
"$D" exec $N sh -c 'echo "BogusOption yes" >> /etc/ssh/sshd_config'
"$D" restart $N >/dev/null; wait_exit $N 60
sect=$(last_section)
crs=$(printf '%s' "$sect" | tr -cd '\r' | wc -c)
note "M31 log: $(echo "$sect" | grep -v '^trader-vps: /' | tail -4 | tr '\n' '|')"
ok M31 "broken sshd_config: exit $(exitcode $N), sshd's error line in the log, $crs CR bytes" \
    sh -c "[ $(exitcode $N) = 1 ] && echo \"\$0\" | grep -q 'Bad configuration option\|BogusOption' && [ $crs = 0 ]" "$sect"
"$D" cp C:/Users/NSDAA/CRYPTO/deploy/router/sshd_config $N:/etc/ssh/sshd_config
dstart $N
w=$(login whoami 2>&1)
ok M32 "sshd_config put back: login '$w'" test "$w" = trader
"$D" stop $N >/dev/null
dump $N final
echo "TOTAL $PASS PASS, $FAIL FAIL" | tee -a "$OUT"
