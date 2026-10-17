#!/bin/bash
# review2-rt simtest.sh: trader-vps 0.1.2 (and 0.1.1 as control) as PID 1 of a user namespace
# with the RouterOS uid map "0 32768 1878523903" (sim/simstart.sh), run in the privileged
# helper rv2rt-h. Root file systems /sim/r012 and /sim/r011 are the images' exports with every
# owner shifted by 32768 (sim/shift.py).
source C:/Users/NSDAA/CRYPTO/.cache/router/review2-rt/lib.sh
OUT=$S/logs/sim-results.txt; CLOG=$S/logs/sim-container-logs.txt; : > "$OUT"; : > "$CLOG"
H=rv2rt-h
hx() { "$D" exec $H sh -c "$1"; }
mkvol() { # mkvol SET: empty volume directories owned and moded like the image's mount points
    hx "mkdir -p /sim/vol/$1/home /sim/vol/$1/data /sim/vol/$1/keys && chown 33768:33768 /sim/vol/$1/home /sim/vol/$1/data && chmod 700 /sim/vol/$1/home && chmod 750 /sim/vol/$1/data && chown 32768:32768 /sim/vol/$1/keys && chmod 700 /sim/vol/$1/keys && chmod 755 /sim/vol/$1"
}
sstart() { # sstart NAME ROOT VOLSET [SIMSIG]: start and wait for sshd (or the exit)
    local i
    "$D" exec -e SIMSIG="${4:-}" $H sh -c '[ -n "$SIMSIG" ] || unset SIMSIG; exec /sim/bin/simstart.sh "$@"' sh "$1" "$2" "/sim/vol/$3" >/dev/null
    for i in $(seq 1 90); do
        hx "grep -q 'Server listening on 0.0.0.0' /sim/run/$1.log || test -s /sim/run/$1.exit" && return 0
        sleep 1
    done
    return 1
}
slog() { hx "cat /sim/run/$1.log"; }
sexit() { hx "cat /sim/run/$1.exit"; }
waitexit() { local i; for i in $(seq 1 ${2:-60}); do hx "test -s /sim/run/$1.exit" && return 0; sleep 0.5; done; return 1; }
pid1() { hx "cat /sim/run/$1.pid1"; }
sig() { hx "kill -s $2 \$(cat /sim/run/$1.pid1)"; }
sin() { local n=$1; shift; "$D" exec $H /sim/bin/sshin.sh "$n" "$@"; }
sdump() { { echo "===== $1 ($2)"; slog "$1"; sexit "$1"; } >> "$CLOG"; }
bit() { echo $(( (0x$1 >> ($2 - 1)) & 1 )); }

# ---- clean root file system, RouterOS uid map --------------------------------------------------
mkvol c2
sstart a /sim/r012 c2 || note "a: not started"
lg=$(slog a)
rp=$(echo "$lg" | grep 'root powers')
note "a: $rp"
ok U01 "first line: uid map 0 32768 1878523903, unprivileged ports from 1024, every capability" \
    sh -c "echo '$rp' | grep -q 'CapEff 000001ffffffffff; uid map (inside outside count) 0 32768 1878523903; unprivileged ports start at 1024'"
ok U02 "no WARNING and no repair on a correctly shifted image and volumes (only first-start lines)" \
    sh -c "! echo \"\$0\" | grep -q 'WARNING\|owner and mode set' && echo \"\$0\" | grep -q 'created a new SSH host key'" "$lg"
w=$(sin a 'id -un; id -u' 2>&1 | tr '\n' ' ')
ok U03 "login inside the user namespace ($w)" test "$w" = "trader 1000 "
t=$(sin a -tt 'tty; exit 0' 2>&1 | tr -d '\r' | tr '\n' ' ')
ok U04 "a session with a terminal stays open in the user namespace (audit refused by the kernel as ECONNREFUSED: $t)" sh -c "echo '$t' | grep -q '/dev/pts/'"
st=$(hx "grep -E '^Sig(Ign|Cgt)' /proc/\$(cat /sim/run/a.pid1)/status" | tr -s '\t\r\n' '  ')
cgt=$(echo "$st" | sed 's/.*SigCgt: \([0-9a-f]*\).*/\1/')
ok U05 "PID 1 in the user namespace: $st -> TERM=$(bit $cgt 15) INT=$(bit $cgt 2) QUIT=$(bit $cgt 3) HUP=$(bit $cgt 1)" \
    sh -c "echo '$st' | grep -q 'SigIgn: 0000000000000000' && [ $(bit $cgt 15)$(bit $cgt 2)$(bit $cgt 3)$(bit $cgt 1) = 1111 ]"
sin a 'tmux new-session -d -s bot "python3 /usr/local/bin/rt-trap.py tmux"; for i in $(seq 1 30); do (sleep 4 </dev/null >/dev/null 2>&1 &); done; sleep 1' >/dev/null 2>&1
sleep 8
z=$(sin a 'ps -eo stat= | grep -c "^Z"; ps -eo comm= | grep -c "^sleep$"' 2>&1 | tr '\n' ' ')
ok U06 "30 orphans in the pid namespace ended: zombies and sleeps left: $z" test "$z" = "0 0 "
sig a INT; waitexit a 30
ok U07 "SIGINT from outside: $(sexit a), log 'received SIGINT'" sh -c "[ '$(sexit a)' = 'exit status 0' ] && \"$D\" exec $H grep -q 'received SIGINT' /sim/run/a.log"
ok U07b "the tmux program got SIGTERM" "$D" exec $H test -e /sim/vol/c2/data/got-SIGTERM-tmux
sdump a "INT"
fp0=$(echo "$lg" | sed -n 's/.*SSH host key fingerprint: //p')
sstart a /sim/r012 c2; sig a QUIT; waitexit a 30
ok U08 "SIGQUIT from outside: $(sexit a), log 'received SIGQUIT'" sh -c "[ '$(sexit a)' = 'exit status 0' ] && \"$D\" exec $H grep -q 'received SIGQUIT' /sim/run/a.log"
sdump a "QUIT"
sstart a /sim/r012 c2
sin a 'setsid nohup python3 /usr/local/bin/rt-trap.py ign ignore </dev/null >/dev/null 2>&1 & sleep 2' >/dev/null 2>&1
r=$("$D" exec $H /sim/bin/rosstop.sh a 10 | tr '\n' ' ')
note "a: $r"
ok U09 "RouterOS-like stop (stop-time 10 s) with a program ignoring SIGTERM: SIGTERM path, killed after 8 s, exit 0 ($r)" \
    sh -c "echo '$r' | grep -q 'catches SIGTERM' && echo '$r' | grep -q 'exit status 0' && \"$D\" exec $H grep -q 'still running after 8 s, now killed' /sim/run/a.log"
sdump a "rosstop with ignorer"
sstart a /sim/r012 c2
hx "kill -s KILL \$(pgrep -P \$(cat /sim/run/a.pid1) -x sshd)"; waitexit a 30
ok U10 "sshd killed: $(sexit a) (1 expected), log 'sshd ended on its own'" sh -c "[ '$(sexit a)' = 'exit status 1' ] && \"$D\" exec $H grep -q 'sshd ended on its own' /sim/run/a.log"
sdump a "sshd killed"
bad=0
for i in 1 2 3 4 5; do
    sstart a /sim/r012 c2
    lg=$(slog a); fp=$(echo "$lg" | sed -n 's/.*SSH host key fingerprint: //p')
    rep=$(echo "$lg" | grep -c 'owner and mode set\|WARNING\|created a new\|prepared an empty')
    w=$(sin a whoami 2>&1)
    hx "/sim/bin/rosstop.sh a 10" >/dev/null
    note "a restart $i: fp $( [ "$fp" = "$fp0" ] && echo same || echo "DIFFERENT $fp") repairs/warnings $rep login $w $(sexit a)"
    { [ "$fp" = "$fp0" ] && [ "$rep" = 0 ] && [ "$w" = trader ] && [ "$(sexit a)" = "exit status 0" ]; } || bad=$((bad + 1))
done
ok U11 "5 restarts on the same volumes in the user namespace: $bad bad" test "$bad" = 0
crs=$(hx "cat /sim/run/a.log" | tr -cd '\r' | wc -c)
ok U12 "no CR byte in the entrypoint's output in the user namespace ($crs)" test "$crs" = 0

# ---- the router's error: /, /etc and /etc/ssh owned by an uid outside the map ------------------
# (as if those directories were extracted by the outside root without the shift; the kernel
# shows them as 65534 inside and even root in the container cannot change them)
for r in r011 r012; do hx "chown 0:0 /sim/$r /sim/$r/etc /sim/$r/etc/ssh"; done
mkvol c3
sstart old /sim/r011 c3
w=$(sin old whoami 2>&1)
lg=$(slog old)
note "0.1.1: $(echo "$lg" | grep -E 'Authentication refused|Failed publickey' | head -2 | tr -d '\r' | tr '\n' '|')"
ok U20 "0.1.1 control reproduces the router: 'Authentication refused: bad ownership or modes for directory /etc/ssh', login refused ($w)" \
    sh -c "echo \"\$0\" | grep -q 'Authentication refused: bad ownership or modes for directory /etc/ssh' && [ '$w' != trader ]" "$lg"
cr11=$(echo "$lg" | tr -cd '\r' | wc -c)
r=$("$D" exec $H /sim/bin/rosstop.sh old 10 | tr '\n' ' ')
ok U21 "0.1.1 control reproduces the router's stop: tini does not catch SIGTERM -> SIGKILL at once ($r); its log has $cr11 CR bytes" \
    sh -c "echo '$r' | grep -q 'not caught, kill immediately'"
sdump old "0.1.1, unmapped /, /etc, /etc/ssh"
mkvol c4
sstart b /sim/r012 c4
w=$(sin b whoami 2>&1)
lg=$(slog b)
note "0.1.2: $(echo "$lg" | grep -E 'WARNING' | sed 's/^trader-vps: //' | tr '\n' '|')"
ok U22 "0.1.2 with the same unmapped /, /etc, /etc/ssh: a WARNING with the 65534 hint for each, StrictModes=no for this start, login works ($w)" \
    sh -c "[ '$w' = trader ] && [ \$(echo \"\$0\" | grep -c 'key path for sshd is not right.*65534') = 3 ] && echo \"\$0\" | grep -q 'runs sshd with StrictModes=no' && echo \"\$0\" | grep -q 'outside the uid map'" "$lg"
scmd=$(hx 'tr "\0" " " < /proc/$(pgrep -P $(cat /sim/run/b.pid1) -x sshd)/cmdline')
ok U23 "sshd really runs with StrictModes=no ($scmd)" sh -c "echo '$scmd' | grep -q 'StrictModes=no'"
hx "/sim/bin/rosstop.sh b 10" >/dev/null
sdump b "0.1.2, unmapped /, /etc, /etc/ssh"
# the same, /etc/ssh also writable by everybody: by design StrictModes stays on, nobody logs in
hx "chmod 777 /sim/r012/etc/ssh"
sstart b /sim/r012 c4
w=$(sin b whoami 2>&1)
lg=$(slog b)
note "0.1.2 (/etc/ssh 65534 777): $(echo "$lg" | grep -E 'WARNING' | sed 's/^trader-vps: //' | tr '\n' '|')"
ok U24 "unmapped /etc/ssh with mode 777: the log says NOBODY CAN LOG IN and names what trader can write; the container keeps running (login: $w)" \
    sh -c "echo \"\$0\" | grep -q 'NOBODY CAN LOG IN' && echo \"\$0\" | grep -q 'trader can write: /etc/ssh' && ! \"$D\" exec $H test -s /sim/run/b.exit" "$lg"
hx "/sim/bin/rosstop.sh b 10" >/dev/null
sdump b "0.1.2, unmapped /etc/ssh 777"
hx "chmod 755 /sim/r012/etc/ssh"
for r in r011 r012; do hx "chown 32768:32768 /sim/$r /sim/$r/etc /sim/$r/etc/ssh"; done

# ---- volume directories made by the outside root (not shifted) ---------------------------------
hx "mkdir -p /sim/vol/c5/home /sim/vol/c5/data /sim/vol/c5/keys && chmod 755 /sim/vol/c5 /sim/vol/c5/*"
sstart c /sim/r012 c5
waitexit c 20
lg=$(slog c)
note "0.1.2 (volumes 65534 755): $(echo "$lg" | grep -E 'WARNING|ERROR' | sed 's/^trader-vps: //' | tr '\n' '|') $(sexit c)"
ok U30 "volumes owned by an uid outside the map: the container stops with a clear reason ($(sexit c))" \
    sh -c "[ '$(sexit c)' = 'exit status 1' ] && echo \"\$0\" | grep -q 'ERROR: cannot give /etc/ssh/keys to 0:0'" "$lg"
sdump c "unmapped volumes"

# ---- PID 1 that inherits SIGTERM ignored (a launcher that ignores it) --------------------------
sstart d /sim/r012 c2 "--ignore-signal=TERM"
st=$(hx "grep -E '^Sig(Ign|Cgt)' /proc/\$(cat /sim/run/d.pid1)/status" | tr -s '\t\r\n' '  ')
lg=$(slog d)
r=$("$D" exec $H /sim/bin/rosstop.sh d 10 | tr '\n' ' ')
note "d: $st; $r"
ok U40 "PID 1 started with SIGTERM ignored: the entrypoint warns that it cannot catch SIGTERM ($st)" \
    sh -c "echo \"\$0\" | grep -qi 'WARNING.*SIGTERM\|WARNING.*signal'" "$lg"
sdump d "TERM ignored on entry"
echo "TOTAL $PASS PASS, $FAIL FAIL" | tee -a "$OUT"
