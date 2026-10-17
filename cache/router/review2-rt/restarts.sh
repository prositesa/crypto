#!/bin/bash
# review2-rt restarts.sh: 20 restarts on the same volumes (10 x docker restart of one container,
# then 10 x a NEW container from the image on the same volumes, like an image update on the
# router). Each start: login works, same host key fingerprint, same owners and modes, no repair
# line after the first start, graceful stop (exit 0, no 'still running').
source C:/Users/NSDAA/CRYPTO/.cache/router/review2-rt/lib.sh
OUT=$S/logs/restarts-results.txt; CLOG=$S/logs/restarts-container-logs.txt; : > "$OUT"; : > "$CLOG"
N=rv2rt-r
STATS='stat -c "%n %u:%g %a" / /etc /etc/ssh /etc/ssh/authorized_keys /etc/ssh/authorized_keys/trader /etc/ssh/keys /etc/ssh/keys/ssh_host_ed25519_key /etc/ssh/keys/ssh_host_ed25519_key.pub /home /home/trader /data /run/sshd'
start $N r
wait_ready $N || note "first start not ready"
fp0=$("$D" logs $N 2>&1 | sed -n 's/.*SSH host key fingerprint: //p' | tail -1)
st0=$("$D" exec $N sh -c "$STATS" | tr -d '\r' | tr '\n' ';')
note "first start: fingerprint $fp0"
note "first start: $st0"
login 'echo hello > ~/persist.txt; mkdir -p ~/.config/x; echo 1 > ~/.config/x/login' >/dev/null 2>&1
bad=0; badlist=
for i in $(seq 1 20); do
    t0=$(now)
    if [ "$i" -le 10 ]; then
        n0=$(listening $N)
        "$D" restart $N >/dev/null
        wait_ready $N $((n0 + 1)) || note "restart $i: not ready"
        sect=$("$D" logs $N 2>&1 | awk '/trader-vps: root powers:/{buf=""} {buf=buf $0 "\n"} END{printf "%s", buf}')
        prev=$("$D" logs $N 2>&1 | awk '/trader-vps: root powers:/{n++} {if (n==c) print}' c=$((i)))
        stopok=$(echo "$prev" | grep -c 'stopped (signal: TERM)')
        stillr=$(echo "$prev" | grep -c 'still running')
    else
        "$D" stop $N >/dev/null
        stopok=$("$D" logs --tail 5 $N 2>&1 | grep -c 'stopped (signal: TERM)'); stillr=$("$D" logs $N 2>&1 | grep -c 'still running')
        ec=$(exitcode $N); [ "$ec" = 0 ] || stopok=0
        dump $N "container before re-create $i"
        start $N r
        wait_ready $N || note "re-create $i: not ready"
        sect=$("$D" logs $N 2>&1)
    fi
    t1=$(now)
    fp=$(echo "$sect" | sed -n 's/.*SSH host key fingerprint: //p' | tail -1)
    repairs=$(echo "$sect" | grep -c 'owner and mode set')
    created=$(echo "$sect" | grep -c 'created a new SSH host key\|prepared an empty')
    checked=$(echo "$sect" | grep -c 'key path checked for sshd')
    warns=$(echo "$sect" | grep -c 'WARNING')
    st=$("$D" exec $N sh -c "$STATS" | tr -d '\r' | tr '\n' ';')
    w=$(login 'cat ~/persist.txt ~/.config/x/login | tr "\n" " "' 2>&1)
    line="#$i $(secs $t0 $t1)s fp=$( [ "$fp" = "$fp0" ] && echo same || echo "DIFFERENT($fp)") repairs=$repairs created=$created checked=$checked warnings=$warns modes=$( [ "$st" = "$st0" ] && echo same || echo "DIFFERENT($st)") login='$w' previous-stop-ok=$stopok still-running=$stillr"
    note "$line"
    if [ "$fp" != "$fp0" ] || [ "$repairs" != 0 ] || [ "$created" != 0 ] || [ "$checked" != 1 ] || [ "$warns" != 0 ] || [ "$st" != "$st0" ] || [ "$w" != "hello 1 " ] || [ "$stopok" -lt 1 ] || [ "$stillr" != 0 ]; then
        bad=$((bad + 1)); badlist="$badlist $i"
    fi
done
ok R01 "20 restarts (10 restart, 10 re-create) on the same volumes: $bad bad cycles ($badlist)" test "$bad" = 0
ok R02 "host key fingerprint unchanged on all 20 ($fp0)" sh -c "! grep -q 'fp=DIFFERENT' '$OUT'"
ok R03 "owners and modes identical on all 20, no repair line after the first start" sh -c "! grep -q 'modes=DIFFERENT' '$OUT' && ! grep -Eq 'repairs=[1-9]' '$OUT'"
"$D" stop $N >/dev/null
crs=$("$D" logs $N 2>&1 | tr -cd '\r' | wc -c)
ok R04 "no CR bytes in the logs ($crs)" test "$crs" = 0
dump $N "final"
echo "TOTAL $PASS PASS, $FAIL FAIL" | tee -a "$OUT"
