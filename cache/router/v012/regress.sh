#!/bin/bash
# Regression tests of trader-vps (default 0.1.2) under arm64 emulation (Git Bash on Windows):
# the 0.1.1 list (.cache/router/regress/regress.sh: SEC-01, F1 runtime adversary, F1 RouterOS
# capabilities; R25 now expects the 700 home) plus the 0.1.2 tests N01-N12 (PID 1 catches the
# stop signals, RouterOS-like stop, orphans, the carriage-return filter, the banner).
# Everything stays in .cache/router/v012; containers and volumes made here are removed at the
# end (checked by R99). The archive checks run separately (archive.sh).
set -u
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")" || exit 2
D="/c/Program Files/Docker/Docker/resources/bin/docker.exe"
IMG=${IMG:-trader-vps:0.1.2}
OLD=${OLD:-trader-vps:0.1.1}
K=../test-keys
H=../regress
OUT=logs/regress-results.txt
CLOG=logs/regress-container-logs.txt
: > "$OUT"
: > "$CLOG"
PASS=0; FAIL=0
rec() { printf '%s %s %s\n' "$1" "$2" "$3" | tee -a "$OUT"; if [ "$2" = PASS ]; then PASS=$((PASS+1)); else FAIL=$((FAIL+1)); fi; }
check() { local id=$1 text=$2; shift 3; if "$@" >/dev/null 2>&1; then rec "$id" PASS "$text"; else rec "$id" FAIL "$text"; fi; }
note() { printf '   %s\n' "$*" | tee -a "$OUT"; }
GOOD=$(cat $K/good_ed25519.pub)
PORT=2231
SSHO=(-p $PORT -o BatchMode=yes -o IdentitiesOnly=yes -o UserKnownHostsFile=/dev/null
      -o StrictHostKeyChecking=no -o ConnectTimeout=30 -o LogLevel=ERROR -i $K/good_ed25519)
login() { ssh "${SSHO[@]}" trader@127.0.0.1 "$@"; }
VOLS() { echo "--mount type=volume,src=rg-$1-home,dst=/home/trader,volume-nocopy --mount type=volume,src=rg-$1-data,dst=/data,volume-nocopy --mount type=volume,src=rg-$1-keys,dst=/etc/ssh/keys,volume-nocopy"; }
MIN7="--cap-drop ALL --cap-add CHOWN --cap-add FOWNER --cap-add SETUID --cap-add SETGID --cap-add SYS_CHROOT --cap-add AUDIT_WRITE --cap-add NET_BIND_SERVICE --sysctl net.ipv4.ip_unprivileged_port_start=1024"
start() { # start NAME VOLSET extra-args...: run detached with the good key on 127.0.0.1:PORT
    local n=$1 v=$2; shift 2
    "$D" rm -f -v "$n" >/dev/null 2>&1
    # shellcheck disable=SC2046
    "$D" run -d --name "$n" --platform linux/arm64 -p 127.0.0.1:$PORT:22 -e AUTHORIZED_KEY="$GOOD" $(VOLS "$v") "$@" "$IMG" >/dev/null
}
wait_ready() { # NAME [COUNT]: until COUNT "Server listening on 0.0.0.0" lines, or the container stopped
    local n=${2:-1} i
    for i in $(seq 1 60); do
        [ "$("$D" logs "$1" 2>&1 | grep -c 'Server listening on 0.0.0.0')" -ge "$n" ] && return 0
        [ "$("$D" inspect -f '{{.State.Running}}' "$1" 2>/dev/null)" = true ] || return 1
        sleep 2
    done
    return 1
}
wait_exit() { local i; for i in $(seq 1 60); do [ "$("$D" inspect -f '{{.State.Running}}' "$1")" = false ] && return 0; sleep 1; done; return 1; }
# trapper.py is v012's own (it records every stop signal, see its header); the others are 0.1.1's
put_helpers() {
    local f
    "$D" cp trapper.py "$1:/usr/local/bin/trapper.py"
    for f in ignorer.py forker.py zombies.py; do "$D" cp "$H/$f" "$1:/usr/local/bin/$f"; done
}
data_files() { "$D" cp "$1:/data/." - 2>/dev/null | tar -tf - 2>/dev/null | sed 's#^\./##' | grep . | sort | tr '\n' ' '; }
dump() { { echo "===== docker logs $1"; "$D" logs "$1" 2>&1; } >> "$CLOG"; }
# start_trappers: a SIGTERM-trapping program in tmux, under setsid+nohup, in the foreground of an
# SSH command, and in the foreground of an SSH session with a terminal (PTY)
start_trappers() {
    login 'tmux new-session -d -s bot "python3 /usr/local/bin/trapper.py tmux"; setsid nohup python3 /usr/local/bin/trapper.py nohup >/dev/null 2>&1 </dev/null & sleep 1' >/dev/null 2>&1
    (login 'python3 /usr/local/bin/trapper.py fg' >/dev/null 2>&1 &)
    (login -tt 'python3 /usr/local/bin/trapper.py pty' >/dev/null 2>&1 &)
    local i; for i in $(seq 1 30); do [ "$("$D" exec -u trader "$1" ls /data | grep -c '^started-')" -ge 4 ] && return 0; sleep 1; done; return 1
}
secs() { awk "BEGIN{printf \"%.2f\", $2-$1}"; }
VOLS_BEFORE=$("$D" volume ls -q | sort)

# ============ SEC-01: process limit for trader ===============================================
start rg1 a
wait_ready rg1
lim=$(login 'echo "$(ulimit -Su) $(ulimit -Hu)"; ulimit -u 5000 2>&1; echo "rc=$?"' 2>&1 | tr '\n' ' ')
check R01 "trader session: soft and hard process limit 4096 ($lim)" -- sh -c "echo '$lim' | grep -q '^4096 4096 '"
check R02 "trader cannot raise the process limit ($lim)" -- sh -c "echo '$lim' | grep -q 'rc=1'"
sl=$("$D" exec rg1 sh -c 'grep "Max processes" /proc/$(pgrep -x -o sshd)/limits' | tr -s ' ')
check R03 "sshd runs with Max processes 4096 4096 ($sl)" -- sh -c "echo '$sl' | grep -q 'Max processes 4096 4096'"
put_helpers rg1
fk=$(login 'python3 /usr/local/bin/forker.py' 2>&1 | tr '\n' ' ')
check R04 "the kernel refuses a fork above trader's process limit ($fk)" -- sh -c "echo '$fk' | grep -Eq 'hard=4096 soft_used=[0-9]+ forks_ok=[1-9][0-9]? error=BlockingIOError errno 11'"
again=$(login whoami 2>&1)
check R05 "a new login works right after trader hit the limit ($again)" -- test "$again" = trader
il=$("$D" logs rg1 2>&1 | grep -c 'at most 4096 processes')
check R06 "the start log names the process limit" -- test "$il" = 1

# ============ 0.1.2: PID 1 catches the stop signals; the log filter ============================
# Under qemu, SigCgt also has qemu's own bits (ILL TRAP BUS FPE SEGV QUIT and two real-time
# ones: 0000000c000004dc, the same for every PID 1 measured, tini included); the bits that the
# guest's handlers add are HUP (1), INT (2), TERM (4000) and CHLD (10000). Native values of the
# same programs: v012/logs/pid1-native.txt.
st1=$("$D" exec rg1 sh -c 'grep -E "^Sig(Blk|Ign|Cgt):" /proc/1/status' | tr -d '\r' | tr '\n' ' ' | tr -s '\t ' ' ')
cgt=$(echo "$st1" | sed -n 's/.*SigCgt: \([0-9a-f]*\).*/\1/p')
note "PID 1 of 0.1.2 (under qemu): $st1"
check N01 "SigCgt of PID 1 has TERM, INT, QUIT and HUP set (caught with handlers): $cgt" -- test -n "$cgt" -a $(( (0x${cgt:-0} & 0x4007) == 0x4007 )) = 1
# Under qemu an ignored SIGQUIT is lost at exec (the new qemu instance keeps its own SIGQUIT
# handler: SigIgn shows 4003, and a SIGQUIT sent to the filter ends it); natively the same
# "trap '' TERM INT QUIT HUP; exec ..." gives SigIgn 4007 and survives all four
# (v012/logs/filter-native.txt). PID 1 never sends SIGQUIT to anyone (a stop sends SIGTERM), so
# here the filter is tested by behaviour with INT, HUP and TERM sent to it directly.
fl=$("$D" exec rg1 sh -c 'p=$(pgrep -x sed); echo "pid=$p ppid=$(ps -o ppid= -p $p | tr -d " ") user=$(ps -o user= -p $p) $(grep SigIgn /proc/$p/status)"' | tr -d '\r' | tr -s '\t ' ' ')
note "log filter: $fl"
na=$("$D" logs rg1 2>&1 | grep -c 'Accepted publickey for trader')
fs=$("$D" exec rg1 sh -c 'p=$(pgrep -x sed); for s in INT HUP TERM; do kill -s $s $p; done; sleep 1; if kill -0 $p 2>/dev/null; then echo "alive $p"; else echo gone; fi' | tr -d '\r')
login true >/dev/null 2>&1; sleep 1
nb=$("$D" logs rg1 2>&1 | grep -c 'Accepted publickey for trader')
check N09 "the log filter (sed, child of PID 1, root) survives INT, HUP and TERM sent to it ($fs) and still passes lines (logins logged $na -> $nb)" -- sh -c "echo '$fl' | grep -q 'ppid=1 user=root' && echo '$fs' | grep -q '^alive ' && [ '$nb' -gt '$na' ]"
nat=$("$D" run --rm --platform linux/amd64 --entrypoint /bin/dash trader-vps-pid1-native:0 -c '(trap "" TERM INT QUIT HUP; exec /bin/sleep 100) & p=$!; /bin/sleep 0.5; while read -r k v; do case $k in SigIgn:) printf "SigIgn %s " "$v";; esac; done < /proc/$p/status; for s in QUIT INT HUP TERM; do kill -s $s $p; done; /bin/sleep 0.5; if kill -0 $p 2>/dev/null; then echo alive; else echo gone; fi; kill -s KILL $p' 2>&1 | tr -d '\r')
check N09n "natively (amd64, Debian's dash): the filter's construct ignores HUP INT QUIT TERM and survives all four ($nat)" -- test "$nat" = "SigIgn 0000000000004007 alive"

# ============ F1 (runtime adversary): every process gets the stop signal =====================
check R10a "four SIGTERM-trapping programs started (tmux, setsid+nohup, ssh command, ssh PTY)" -- start_trappers rg1
t0=$(date +%s.%N); "$D" stop rg1 >/dev/null; t1=$(date +%s.%N); st=$(secs "$t0" "$t1")
code=$("$D" inspect -f '{{.State.ExitCode}}' rg1)
got=$(data_files rg1)
note "/data after docker stop: $got"
for w in tmux nohup fg pty; do
    check "R10-$w" "docker stop: the $w program received SIGTERM" -- sh -c "echo '$got' | grep -q 'got-$w-SIGTERM'"
done
check R11 "docker stop finished in ${st} s (< 5 s) with exit code 0 ($code)" -- awk "BEGIN{exit !($st < 5 && $code == 0)}"
check R12 "log: received SIGTERM, then stopped (signal: TERM)" -- sh -c "'$D' logs rg1 2>&1 | grep -q 'received SIGTERM: SIGTERM to every process' && '$D' logs rg1 2>&1 | grep -q 'stopped (signal: TERM)'"
check R13 "sshd itself logged the SIGTERM" -- sh -c "'$D' logs rg1 2>&1 | grep -q 'Received signal 15; terminating'"
check N03 "about 1 s: the stop with every program obeying took ${st} s (< 2 s)" -- awk "BEGIN{exit !($st < 2)}"
check N04 "the orphan (setsid+nohup, child of PID 1) was collected during the stop: no 'still running' line" -- sh -c "! '$D' logs rg1 2>&1 | grep -q 'still running after'"
ncr=$("$D" logs rg1 2>&1 | tr -cd '\r' | wc -c | tr -d ' ')
check N07 "no carriage return in the container log ($ncr bytes), sshd lines intact" -- sh -c "[ '$ncr' = 0 ] && '$D' logs rg1 2>&1 | grep -qx 'Server listening on 0.0.0.0 port 22.' && '$D' logs rg1 2>&1 | grep -qx 'Received signal 15; terminating.'"
dump rg1

# docker kill -s INT: the same graceful stop
start rg2 b
wait_ready rg2; put_helpers rg2
check R14a "trapping programs started for the INT test" -- start_trappers rg2
"$D" kill -s INT rg2 >/dev/null
wait_exit rg2
code=$("$D" inspect -f '{{.State.ExitCode}}' rg2); got=$(data_files rg2)
check R14 "docker kill -s INT: tmux and ssh programs got SIGTERM, exit code 0 ($code; $got)" -- sh -c "[ '$code' = 0 ] && echo '$got' | grep -q got-tmux-SIGTERM && echo '$got' | grep -q got-fg-SIGTERM"
check R14b "log: received SIGINT" -- sh -c "'$D' logs rg2 2>&1 | grep -q 'received SIGINT: SIGTERM to every process'"
dump rg2

# a program that ignores SIGTERM is killed after the 8 s grace, then the container exits 0
start rg3 c
wait_ready rg3; put_helpers rg3
login 'setsid nohup python3 /usr/local/bin/ignorer.py >/dev/null 2>&1 </dev/null & sleep 2' >/dev/null 2>&1
t0=$(date +%s.%N); "$D" stop -t 30 rg3 >/dev/null; t1=$(date +%s.%N); st=$(secs "$t0" "$t1")
code=$("$D" inspect -f '{{.State.ExitCode}}' rg3)
check R15 "a program ignoring SIGTERM is killed after the grace: stop took ${st} s (8-14 s), exit $code" -- awk "BEGIN{exit !($st >= 7.9 && $st < 14 && $code == 0)}"
kl=$("$D" logs rg3 2>&1 | grep 'still running after 8 s')
note "log: $kl"
check R15b "the log names the process that had to be killed" -- sh -c "echo '$kl' | grep -q 'python3'"
dump rg3

# SIGHUP: sshd reloads, the container keeps running, nobody else gets a signal
start rg4 d
wait_ready rg4; put_helpers rg4
login 'tmux new-session -d -s bot "python3 /usr/local/bin/trapper.py tmux"; sleep 1' >/dev/null 2>&1
sed_before=$("$D" exec rg4 pgrep -x sed | tr -d '\r')
"$D" kill -s HUP rg4 >/dev/null
check R16 "after SIGHUP sshd listens again (restart logged)" -- wait_ready rg4 2
sed_after=$("$D" exec rg4 pgrep -x sed | tr -d '\r')
check N10 "after SIGHUP the same log filter runs ($sed_before = $sed_after) and passed sshd's restart lines on" -- sh -c "[ -n '$sed_before' ] && [ '$sed_before' = '$sed_after' ] && [ \$('$D' logs rg4 2>&1 | grep -cx 'Server listening on 0.0.0.0 port 22.') = 2 ]"
run=$("$D" inspect -f '{{.State.Running}}' rg4)
who=$(login whoami 2>&1)
check R16b "after SIGHUP the container still runs ($run) and a login works ($who)" -- sh -c "[ '$run' = true ] && [ '$who' = trader ]"
check R16c "sshd logged its SIGHUP restart" -- sh -c "'$D' logs rg4 2>&1 | grep -q 'Received SIGHUP; restarting'"
got=$("$D" exec rg4 ls /data | tr '\n' ' ')
check R16d "the SIGHUP was not passed to trader's programs ($got)" -- sh -c "! echo '$got' | grep -q got-"
# sshd ends on its own: the container stops too, the programs get SIGTERM, exit code 1
sp=$("$D" exec rg4 pgrep -x -o sshd)
"$D" exec rg4 kill -TERM "$sp"
wait_exit rg4
code=$("$D" inspect -f '{{.State.ExitCode}}' rg4); got=$(data_files rg4)
check R17 "sshd killed from inside: container exits 1 ($code), tmux program got SIGTERM ($got)" -- sh -c "[ '$code' = 1 ] && echo '$got' | grep -q got-tmux-SIGTERM"
check R17b "log: sshd ended on its own" -- sh -c "'$D' logs rg4 2>&1 | grep -q 'sshd ended on its own'"
dump rg4

# zombies: 100 orphans and a non-reaping parent; nothing is left as a zombie
start rg5 e
wait_ready rg5; put_helpers rg5
login 'python3 /usr/local/bin/zombies.py' >/dev/null 2>&1
sleep 14
zb=$("$D" exec rg5 ps -eo stat= | grep -c '^Z')
check R18 "no zombie left 14 s after 100 orphans and a non-reaping parent ($zb)" -- test "$zb" = 0
"$D" rm -f -v rg5 >/dev/null

# ============ F1 (RouterOS): capabilities, uid map, devpts, owner changes only when needed ======
# smallest set (7 capabilities, no CAP_KILL) with unprivileged ports from 1024, fresh volumes
start rg6 f $MIN7
check R20 "smallest capability set, ports from 1024, fresh volumes: sshd listens" -- wait_ready rg6
pty=$(login -tt tty 2>&1 | tr -d '\r' | tr '\n' ' ')
check R20b "login with a terminal works under the smallest set ($pty)" -- sh -c "echo '$pty' | grep -q '^/dev/pts/'"
rp=$("$D" logs rg6 2>&1 | grep 'root powers')
note "log: $rp"
check R21 "log: CapEff 200404c9, the uid map and unprivileged ports 1024" -- sh -c "echo '$rp' | grep -q 'CapEff 00000000200404c9; uid map (inside outside count) 0 0 4294967295; unprivileged ports start at 1024'"
check R21b "no capability warning under the smallest set" -- sh -c "! '$D' logs rg6 2>&1 | grep -q 'capability CAP_'"
put_helpers rg6
check R22a "trapping programs started under the smallest set" -- start_trappers rg6
"$D" stop rg6 >/dev/null
got=$(data_files rg6)
check R22 "without CAP_KILL the stop still reaches trader's programs ($got)" -- sh -c "echo '$got' | grep -q got-tmux-SIGTERM && echo '$got' | grep -q got-nohup-SIGTERM && echo '$got' | grep -q got-fg-SIGTERM && echo '$got' | grep -q got-pty-SIGTERM"
dump rg6
"$D" rm -f -v rg6 >/dev/null
# second start on the same (prepared) volumes without CHOWN, FOWNER and DAC_OVERRIDE
start rg7 f --cap-drop CHOWN --cap-drop FOWNER --cap-drop DAC_OVERRIDE
check R23 "second start without CHOWN, FOWNER, DAC_OVERRIDE: sshd listens" -- wait_ready rg7
who=$(login whoami 2>&1)
check R23b "and a login works ($who)" -- test "$who" = trader
check R23c "no owner or mode was changed on the second start" -- sh -c "! '$D' logs rg7 2>&1 | grep -q 'owner and mode set'"
check R23d "the empty-home step did not run again (checked as trader)" -- sh -c "! '$D' logs rg7 2>&1 | grep -q 'prepared an empty'"
w=$("$D" logs rg7 2>&1 | grep 'capability CAP_' | tr '\n' ' ')
check R24 "warnings name the missing capabilities ($w)" -- sh -c "echo '$w' | grep -q 'CAP_CHOWN is missing' && echo '$w' | grep -q 'CAP_FOWNER is missing'"
# a mode drift on trader's home is repaired as trader (no CAP_FOWNER needed)
"$D" exec -u trader rg7 chmod 777 /home/trader
"$D" rm -f -v rg7 >/dev/null
start rg7 f --cap-drop CHOWN --cap-drop FOWNER --cap-drop DAC_OVERRIDE
wait_ready rg7
md=$("$D" exec rg7 stat -c '%u:%g %a' /home/trader)
check R25 "a 777 home is set back to 1000:1000 700 without CAP_FOWNER ($md)" -- test "$md" = "1000:1000 700"
dump rg7
"$D" rm -f -v rg7 >/dev/null
# fresh volumes without CAP_CHOWN: a clear error, exit 1
start rg8 g --cap-drop CHOWN
wait_exit rg8
code=$("$D" inspect -f '{{.State.ExitCode}}' rg8)
er=$("$D" logs rg8 2>&1 | grep 'ERROR')
note "log: $er"
check R26 "fresh volumes without CAP_CHOWN: exit 1 ($code) and the error names CAP_CHOWN" -- sh -c "[ '$code' = 1 ] && echo '$er' | grep -q 'is CAP_CHOWN missing'"
check R26b "and the warning before it says what fails" -- sh -c "'$D' logs rg8 2>&1 | grep -q 'CAP_CHOWN is missing: an empty volume cannot be given to trader'"
dump rg8
"$D" rm -f -v rg8 >/dev/null
# ports from 1024 without NET_BIND_SERVICE: warning, sshd cannot bind, container exits 1
start rg9 h --sysctl net.ipv4.ip_unprivileged_port_start=1024 --cap-drop NET_BIND_SERVICE
wait_exit rg9
code=$("$D" inspect -f '{{.State.ExitCode}}' rg9)
check R27 "no NET_BIND_SERVICE with ports from 1024: warning, then exit 1 ($code)" -- sh -c "[ '$code' = 1 ] && '$D' logs rg9 2>&1 | grep -q 'CAP_NET_BIND_SERVICE is missing: sshd cannot listen on port 22' && '$D' logs rg9 2>&1 | grep -q 'sshd ended on its own'"
dump rg9
"$D" rm -f -v rg9 >/dev/null
# no AUDIT_WRITE: warning that terminal sessions break
start rg10 h --cap-drop AUDIT_WRITE
wait_ready rg10
check R28 "no AUDIT_WRITE: the warning says terminal sessions are closed" -- sh -c "'$D' logs rg10 2>&1 | grep -q 'CAP_AUDIT_WRITE is missing: every SSH session with a terminal is closed at once'"
"$D" rm -f -v rg10 >/dev/null
# no devpts
start rg11 h --mount type=tmpfs,dst=/dev/pts
wait_ready rg11
check R29 "no devpts on /dev/pts: warning logged" -- sh -c "'$D' logs rg11 2>&1 | grep -q 'no devpts on /dev/pts'"
"$D" rm -f -v rg11 >/dev/null
# Docker's default set: no warning at all
start rg12 h
wait_ready rg12
check R30 "Docker default capabilities and volumes: no WARNING line" -- sh -c "! '$D' logs rg12 2>&1 | grep -q 'WARNING'"
"$D" rm -f -v rg12 >/dev/null

# ============ 0.1.2: a late orphan, the banner, a RouterOS-like stop, SIGQUIT ================
banner() { timeout 15 bash -c "exec 3<>/dev/tcp/127.0.0.1/$PORT; IFS= read -r l <&3; printf '%s' \"\$l\"" 2>/dev/null | tr -d '\r'; }
start rg13 i
wait_ready rg13; put_helpers rg13
# an orphan: its parent (the SSH command's shell) exits at once, it ends 6 s later
login 'setsid nohup sleep 6 >/dev/null 2>&1 </dev/null &' >/dev/null 2>&1
sleep 2
op=$("$D" exec rg13 sh -c 'for p in $(pgrep -x sleep); do echo "$p:$(ps -o ppid= -p $p | tr -d " ")"; done' | tr -d '\r' | tr '\n' ' ')
sleep 8
zb=$("$D" exec rg13 sh -c 'ps -eo stat= | grep -c "^Z" || true' | tr -d '\r')
sl=$("$D" exec rg13 sh -c 'pgrep -x sleep || true' | tr -d '\r')
check N05 "an orphan of PID 1 (pid:ppid $op) that ends 6 s later is collected: zombies $zb, left ${sl:-none}" -- sh -c "echo '$op' | grep -Eq '[0-9]+:1 ' && [ '$zb' = 0 ] && [ -z '$sl' ]"
bn=$(banner)
check N08 "the protocol banner has no Debian revision ($bn)" -- sh -c "echo '$bn' | grep -Eq '^SSH-2\.0-OpenSSH_[0-9.p]+$'"
# RouterOS (log of 2026-10-15): it reads whether PID 1 CATCHES the stop signal; if not, it sends
# SIGKILL at once. The same decision here, then SIGTERM only (docker kill, no SIGKILL backup).
check N02a "four SIGTERM-trapping programs started for the RouterOS-like stop" -- start_trappers rg13
cgt=$("$D" exec rg13 sh -c 'grep "^SigCgt:" /proc/1/status' | tr -d '\r' | awk '{print $2}')
if [ $(( (0x${cgt:-0} >> 14) & 1 )) = 1 ]; then
    act="SIGTERM, then wait"
    t0=$(date +%s.%N); "$D" kill -s TERM rg13 >/dev/null; code=$("$D" wait rg13 | tr -d '\r'); t1=$(date +%s.%N)
else
    act="SIGKILL at once (not caught)"
    t0=$(date +%s.%N); "$D" kill -s KILL rg13 >/dev/null; code=$("$D" wait rg13 | tr -d '\r'); t1=$(date +%s.%N)
fi
st=$(secs "$t0" "$t1"); got=$(data_files rg13)
note "RouterOS-like stop: SigCgt $cgt -> $act; exited after $st s with $code; /data: $got"
check N02 "RouterOS-like stop: SIGTERM is caught, so SIGTERM (not SIGKILL); exit 0 after ${st} s; all four programs got SIGTERM" -- sh -c "[ '$act' = 'SIGTERM, then wait' ] && [ '$code' = 0 ] && awk 'BEGIN{exit !($st < 2.5)}' && for w in tmux nohup fg pty; do echo '$got' | grep -q got-\$w-SIGTERM || exit 1; done && '$D' logs rg13 2>&1 | grep -q 'stopped (signal: TERM)'"
dump rg13
"$D" rm -f -v rg13 >/dev/null
# SIGQUIT (RouterOS stop-signal 3) gives the same graceful stop
start rg15 j
wait_ready rg15
"$D" kill -s QUIT rg15 >/dev/null
code=$("$D" wait rg15 | tr -d '\r')
check N12 "docker kill -s QUIT: graceful stop, exit code 0 ($code)" -- sh -c "[ '$code' = 0 ] && '$D' logs rg15 2>&1 | grep -q 'received SIGQUIT: SIGTERM to every process' && '$D' logs rg15 2>&1 | grep -q 'stopped (signal: QUIT)'"
dump rg15
"$D" rm -f -v rg15 >/dev/null
# controls with 0.1.1: the same measurements DO see a carriage return and the Debian banner
"$D" rm -f -v rg14 >/dev/null 2>&1
"$D" run -d --name rg14 --platform linux/arm64 -p 127.0.0.1:$PORT:22 -e AUTHORIZED_KEY="$GOOD" $(VOLS k) "$OLD" >/dev/null
wait_ready rg14
ob=$(banner)
ocr=$("$D" logs rg14 2>&1 | tr -cd '\r' | wc -c | tr -d ' ')
check N07b "control 0.1.1: the same count finds carriage returns in its log ($ocr bytes)" -- test "$ocr" -gt 0
check N08b "control 0.1.1: the same read finds the Debian revision in its banner ($ob)" -- sh -c "echo '$ob' | grep -q 'Debian'"
"$D" rm -f -v rg14 >/dev/null
# ============ cleanup ===========================================================================
for c in rg1 rg2 rg3 rg4 rg5 rg6 rg7 rg8 rg9 rg10 rg11 rg12 rg13 rg14 rg15; do "$D" rm -f -v "$c" >/dev/null 2>&1; done
for v in $("$D" volume ls -q | grep '^rg-'); do "$D" volume rm "$v" >/dev/null; done
left_c=$("$D" ps -a --format '{{.Names}}' | grep -c '^rg')
VOLS_AFTER=$("$D" volume ls -q | sort)
check R99 "regression containers and volumes removed (containers left: $left_c; volume list as before)" -- test "$left_c" = 0 -a "$VOLS_BEFORE" = "$VOLS_AFTER"
printf 'TOTAL PASS=%s FAIL=%s\n' "$PASS" "$FAIL" | tee -a "$OUT"
