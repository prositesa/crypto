#!/bin/bash
# Throwaway acceptance tests of trader-vps (default 0.1.2; IMG=... to change) under arm64
# emulation (Git Bash on Windows). The 0.1.1 list (.cache/router/run-tests.sh), with T12 changed
# for the new PID 1. Everything it writes stays in .cache/router/v012; it removes its containers
# and volumes at the end.
set -u
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")" || exit 2
D="/c/Program Files/Docker/Docker/resources/bin/docker.exe"
IMG=${IMG:-trader-vps:0.1.2}
K=../test-keys
OUT=logs/test-results.txt
: > "$OUT"
: > logs/container-logs.txt
PASS=0; FAIL=0
rec() { # rec ID RESULT TEXT
    printf '%s %s %s\n' "$1" "$2" "$3" | tee -a "$OUT"
    if [ "$2" = PASS ]; then PASS=$((PASS+1)); else FAIL=$((FAIL+1)); fi
}
check() { # check ID TEXT -- command...
    local id=$1 text=$2; shift 3
    if "$@" >/dev/null 2>&1; then rec "$id" PASS "$text"; else rec "$id" FAIL "$text"; fi
}
note() { printf '   %s\n' "$*" | tee -a "$OUT"; }
VOLS="--mount type=volume,src=tv-home,dst=/home/trader,volume-nocopy --mount type=volume,src=tv-data,dst=/data,volume-nocopy --mount type=volume,src=tv-keys,dst=/etc/ssh/keys,volume-nocopy"
SSHO=(-p 2222 -o BatchMode=yes -o IdentitiesOnly=yes -o UserKnownHostsFile=/dev/null
      -o StrictHostKeyChecking=no -o ConnectTimeout=30 -o LogLevel=ERROR)
GOOD=$(cat $K/good_ed25519.pub)
ECDSA=$(cat $K/good_ecdsa.pub)
RSA=$(cat $K/bad_rsa.pub)
GOOD_BLOB=$(cut -d' ' -f2 < $K/good_ed25519.pub)
ECDSA_BLOB=$(cut -d' ' -f2 < $K/good_ecdsa.pub)
WRONG=$(cat $K/wrong_ed25519.pub)

wait_ready() { # wait_ready NAME: until sshd listens or the container stops (max 90 s)
    local i
    for i in $(seq 1 45); do
        "$D" logs "$1" 2>&1 | grep -q "Server listening" && return 0
        [ "$("$D" inspect -f '{{.State.Running}}' "$1" 2>/dev/null)" = true ] || return 1
        sleep 2
    done
    return 1
}
dump_logs() { { echo "===== docker logs $1"; "$D" logs "$1" 2>&1; } >> logs/container-logs.txt; }
cleanup() {
    "$D" rm -f -v tv1 tv2 tv3 tv4 tvbad >/dev/null 2>&1
    "$D" volume rm tv-home tv-data tv-keys >/dev/null 2>&1
}
login() { ssh "${SSHO[@]}" -i "$1" "$2@127.0.0.1" "${@:3}"; }
hostfp() { ssh-keyscan -p 2222 -t ed25519 127.0.0.1 2>/dev/null | ssh-keygen -l -f - | awk '{print $2}'; }

cleanup
VOLS_BEFORE=$("$D" volume ls -q | sort)
for v in tv-home tv-data tv-keys; do "$D" volume create $v >/dev/null; done

# --- image facts ---------------------------------------------------------------------------
arch=$("$D" image inspect -f '{{.Os}}/{{.Architecture}}' $IMG)
check T01 "image platform is linux/arm64 (got $arch)" -- test "$arch" = linux/arm64
base=$("$D" image inspect -f '{{index .Config.Labels "org.opencontainers.image.base.digest"}}' $IMG)
note "base digest label: $base"
ep=$("$D" image inspect -f '{{json .Config.Entrypoint}} user={{.Config.User}} vols={{json .Config.Volumes}}' $IMG)
note "config: $ep"

# --- first start: valid ed25519 key, empty volumes (as on the router) ------------------------
"$D" run -d --name tv1 --platform linux/arm64 -p 127.0.0.1:2222:22 -e AUTHORIZED_KEY="$GOOD" $VOLS $IMG >/dev/null
check T02 "container starts and sshd listens (empty volumes)" -- wait_ready tv1
check T03 "log names the host key fingerprint on start" -- sh -c "'$D' logs tv1 2>&1 | grep -q 'SSH host key fingerprint: 256 SHA256:'"
check T04 "log says the key was accepted (fingerprint, no raw key)" -- sh -c "'$D' logs tv1 2>&1 | grep -q 'authorized key for trader: 256 SHA256:'"
out=$(login $K/good_ed25519 trader id 2>&1)
check T05 "throwaway ed25519 key logs in as trader: $out" -- test "$out" = "uid=1000(trader) gid=1000(trader) groups=1000(trader)"
py=$(login $K/good_ed25519 trader python3 --version 2>&1)
check T06 "python3 --version is 3.14.x ($py)" -- sh -c "echo '$py' | grep -Eq '^Python 3\.14\.[0-9]+$'"
nd=$(login $K/good_ed25519 trader 'node --version; node -e "console.log(6*7)"; npm --version' 2>&1 | tr '\n' ' ')
check T07 "node and npm run ($nd)" -- sh -c "echo '$nd' | grep -Eq '^v[0-9]+\.[0-9]+\.[0-9]+ 42 [0-9]+\.[0-9]+\.[0-9]+ $'"
sd=$(login $K/good_ed25519 trader 'command -v sudo || echo NO_SUDO; id -Gn; find / -xdev -perm /6000 -type f 2>/dev/null | wc -l' 2>&1 | tr '\n' ' ')
check T08 "no sudo, only group trader, no set-uid/set-gid file ($sd)" -- test "$sd" = "NO_SUDO trader 0 "
tz=$(login $K/good_ed25519 trader 'date +%Z; cat /etc/timezone; readlink /etc/localtime; echo $TZ; python3 -c "import time;print(time.tzname[0])"' 2>&1 | tr '\n' ' ')
check T09 "timezone is UTC ($tz)" -- test "$tz" = "UTC Etc/UTC /usr/share/zoneinfo/Etc/UTC UTC UTC "
lg=$(login $K/good_ed25519 trader 'bash -lc "echo \$PYTHONUTF8 \$NPM_CONFIG_PREFIX; command -v python3"' 2>&1 | tr '\n' ' ')
check T10 "login shell: PYTHONUTF8=1, npm prefix in the home, python3 is 3.14 ($lg)" -- test "$lg" = "1 /home/trader/.local /usr/local/bin/python3 "
sh_root=$("$D" exec tv1 sh -c 'grep "^root:" /etc/shadow | cut -d: -f2; grep "^trader:" /etc/shadow | cut -d: -f2' | tr '\n' ' ')
check T11 "root password locked (!), trader has no password (*) ($sh_root)" -- sh -c "echo '$sh_root' | grep -Eq '^![^ ]* \* $'"
pid1=$("$D" exec tv1 ps -o comm= -p 1)
pid1cmd=$("$D" exec tv1 sh -c 'tr "\0" " " < /proc/1/cmdline')
check T12 "PID 1 is the entrypoint itself, no tini ($pid1; $pid1cmd)" -- sh -c "[ '$pid1' = trader-vps-entr ] && echo '$pid1cmd' | grep -q '/bin/sh /usr/local/sbin/trader-vps-entrypoint' && ! '$D' exec tv1 pgrep -x tini"
win=$(/c/Windows/System32/OpenSSH/ssh.exe -p 2222 -o BatchMode=yes -o IdentitiesOnly=yes -o UserKnownHostsFile=NUL -o StrictHostKeyChecking=no -o LogLevel=ERROR -i "$(cygpath -w $K/good_ed25519)" trader@127.0.0.1 whoami 2>&1 | tr -d '\r')
check T13 "Windows OpenSSH 9.5 client also logs in ($win)" -- test "$win" = trader
sf=$(printf 'put %s /data/sftp-test.pub\nls /data\n' "$K/good_ed25519.pub" | sftp -P 2222 -b - -o IdentitiesOnly=yes -o UserKnownHostsFile=/dev/null -o StrictHostKeyChecking=no -o LogLevel=ERROR -i $K/good_ed25519 trader@127.0.0.1 2>&1 | tr '\n' ' ')
check T14 "sftp works for trader into /data ($sf)" -- sh -c "echo '$sf' | grep -q sftp-test.pub"
# zombie reaping: an orphan child is re-parented to PID 1 and must be reaped
login $K/good_ed25519 trader '(sleep 1 &) ; true' >/dev/null 2>&1
sleep 4
zb=$("$D" exec tv1 sh -c 'ps -eo stat= | grep -c "^Z" || true')
check T15 "no zombie after an orphaned child exits ($zb)" -- test "$zb" = 0
# --- refusals (after the positive checks: OpenSSH penalises a source after failures) -------
fw=$(timeout 60 ssh "${SSHO[@]}" -i $K/good_ed25519 -W 127.0.0.1:22 trader@127.0.0.1 2>&1 </dev/null | tr '\n' ' ')
check T16 "TCP forwarding (ssh -W) refused ($fw)" -- sh -c "echo '$fw' | grep -qi 'prohibited\|forwarding failed'"
pw=$(ssh -p 2222 -o BatchMode=no -o PreferredAuthentications=password,keyboard-interactive -o PubkeyAuthentication=no -o NumberOfPasswordPrompts=0 -o UserKnownHostsFile=/dev/null -o StrictHostKeyChecking=no -o ConnectTimeout=30 trader@127.0.0.1 true 2>&1 </dev/null | tr '\n' ' ')
check T17 "password and keyboard-interactive login refused; server offers publickey only ($pw)" -- sh -c "echo '$pw' | grep -q 'Permission denied (publickey)'"
rt=$(login $K/good_ed25519 root true 2>&1 | tr '\n' ' ')
check T18 "root login refused even with the authorized key ($rt)" -- sh -c "echo '$rt' | grep -q 'Permission denied'"
wk=$(login $K/wrong_ed25519 trader true 2>&1 | tr '\n' ' ')
check T19 "a wrong ed25519 key is refused ($wk)" -- sh -c "echo '$wk' | grep -q 'Permission denied'"
sleep 2
check T20 "sshd logged the root refusal (User root not allowed)" -- sh -c "'$D' logs tv1 2>&1 | grep -q 'User root not allowed because'"
check T20b "sshd logged the refused forwarding request" -- sh -c "'$D' logs tv1 2>&1 | grep -q 'refused local port forward'"
check T21 "sshd logged the accepted trader login with the key fingerprint" -- sh -c "'$D' logs tv1 2>&1 | grep -q 'Accepted publickey for trader from .* ED25519 SHA256:'"
fp1=$(hostfp)
note "host key fingerprint seen by a client, first container: $fp1"

# --- stop time with an open session ------------------------------------------------------
(login $K/good_ed25519 trader 'sleep 120' >/dev/null 2>&1 &)
sleep 5
t0=$(date +%s.%N); "$D" stop tv1 >/dev/null; t1=$(date +%s.%N)
st=$(awk "BEGIN{printf \"%.1f\", $t1-$t0}")
code=$("$D" inspect -f '{{.State.ExitCode}}' tv1)
check T22 "docker stop returns within 10 s with an SSH session open (${st} s, exit code $code)" -- awk "BEGIN{exit !($st < 10)}"
check T23 "sshd logged the SIGTERM" -- sh -c "'$D' logs tv1 2>&1 | grep -q 'Received signal 15'"
dump_logs tv1
"$D" rm -v tv1 >/dev/null

# --- container removed and created again on the same volumes: same host key; ecdsa key -----
"$D" run -d --name tv2 --platform linux/arm64 -p 127.0.0.1:2222:22 -e AUTHORIZED_KEY="$ECDSA" $VOLS $IMG >/dev/null
wait_ready tv2
fp2=$(hostfp)
check T24 "host key fingerprint unchanged after rm + run on the same volumes ($fp1 = $fp2)" -- test -n "$fp1" -a "$fp1" = "$fp2"
check T25 "no new host key created on the second start" -- sh -c "! '$D' logs tv2 2>&1 | grep -q 'created a new SSH host key'"
ec=$(login $K/good_ecdsa trader whoami 2>&1)
check T26 "an ecdsa key given by AUTHORIZED_KEY logs in ($ec)" -- test "$ec" = trader
old=$(login $K/good_ed25519 trader whoami 2>&1 | tr '\n' ' ')
check T27 "the previous ed25519 key no longer works after the key changed ($old)" -- sh -c "echo '$old' | grep -q 'Permission denied'"
hp=$(login $K/good_ecdsa trader 'ls /data; ls -A ~ | tr "\n" " "' 2>&1 | tr '\n' ' ')
check T28 "files in /data and the home survived the new container ($hp)" -- sh -c "echo '$hp' | grep -q sftp-test.pub"
dump_logs tv2
"$D" rm -f -v tv2 >/dev/null

# --- no key at all ---------------------------------------------------------------------------
"$D" run -d --name tv3 --platform linux/arm64 -p 127.0.0.1:2222:22 $VOLS $IMG >/dev/null
check T29 "no AUTHORIZED_KEY: container still starts and sshd listens" -- wait_ready tv3
check T30 "no AUTHORIZED_KEY: log says plainly that nobody can log in" -- sh -c "'$D' logs tv3 2>&1 | grep -q 'AUTHORIZED_KEY is not set: NOBODY CAN LOG IN over SSH'"
nk=$(login $K/good_ed25519 trader true 2>&1 | tr '\n' ' ')
check T31 "no AUTHORIZED_KEY: the earlier good key is refused ($nk)" -- sh -c "echo '$nk' | grep -q 'Permission denied'"
# a key file left in the container file system from an earlier start never survives a restart
"$D" cp $K/good_ed25519.pub tv3:/etc/ssh/authorized_keys/trader
check T32a "a stale key file was planted in the container file system" -- "$D" exec tv3 test -e /etc/ssh/authorized_keys/trader
"$D" restart tv3 >/dev/null
for i in $(seq 1 45); do
    [ "$("$D" logs tv3 2>&1 | grep -c 'Server listening on 0.0.0.0')" -ge 2 ] && break; sleep 2
done
check T32 "the stale key file is deleted on restart (env is the only source)" -- sh -c "! '$D' exec tv3 test -e /etc/ssh/authorized_keys/trader"
sk=$(login $K/good_ed25519 trader true 2>&1 | tr '\n' ' ')
check T32b "after the restart the planted key is refused ($sk)" -- sh -c "echo '$sk' | grep -q 'Permission denied'"
dump_logs tv3
"$D" rm -f -v tv3 >/dev/null

# --- invalid AUTHORIZED_KEY values: refused, nothing written, reason logged ------------------
bad_case() { # bad_case ID TEXT EXPECTED_REASON_FRAGMENT VALUE
    local id=$1 text=$2 reason=$3 value=$4
    "$D" rm -f -v tvbad >/dev/null 2>&1
    "$D" run -d --name tvbad --platform linux/arm64 -e AUTHORIZED_KEY="$value" $VOLS $IMG >/dev/null
    wait_ready tvbad
    local logs; logs=$("$D" logs tvbad 2>&1)
    local written=no pwned=no
    "$D" exec tvbad test -e /etc/ssh/authorized_keys/trader && written=yes
    "$D" exec tvbad sh -c 'ls /tmp/pwned* /pwned* 2>/dev/null | grep -q .' && pwned=yes
    local line; line=$(printf '%s\n' "$logs" | grep 'AUTHORIZED_KEY refused' | head -1)
    if printf '%s' "$logs" | grep -q "AUTHORIZED_KEY refused: .*$reason" \
        && printf '%s' "$logs" | grep -q 'Nothing was written: NOBODY CAN LOG IN' \
        && printf '%s' "$logs" | grep -q 'Server listening' \
        && [ $written = no ] && [ $pwned = no ] \
        && ! printf '%s' "$logs" | grep -qF "$GOOD_BLOB"; then
        rec "$id" PASS "$text"
    else
        rec "$id" FAIL "$text (written=$written pwned=$pwned)"
    fi
    note "log: $line"
    dump_logs tvbad
}
bad_case B01 "two keys on two lines" "line break" "$GOOD
$WRONG"
bad_case B02 "two keys on one line" "words" "$GOOD $WRONG"
bad_case B03 "option with quotes: command=\"...\" before the key" "character other than" "command=\"/bin/sh\" $GOOD"
bad_case B04 "options with a comma: restrict,pty before the key" "character other than" "restrict,pty $GOOD"
bad_case B05 "option without punctuation: no-pty before the key" "first word is not" "no-pty $GOOD"
bad_case B06 "a newline at the end" "line break" "$GOOD
"
bad_case B07 "shell metacharacters: \$(touch /tmp/pwned)" "character other than" "$GOOD \$(touch /tmp/pwned)"
bad_case B08 "shell metacharacters: backticks" "character other than" "$GOOD \`touch /tmp/pwned2\`"
bad_case B09 "shell metacharacters: ; && |" "character other than" "$GOOD; touch /tmp/pwned3 && id | cat"
bad_case B10 "an rsa key" "RSA and DSA keys are not accepted" "$RSA"
bad_case B11 "ssh-ed25519 label on ecdsa key data (type mismatch)" "ssh-keygen cannot read it" "ssh-ed25519 $ECDSA_BLOB mismatch"
bad_case B12 "damaged (truncated) key data" "ssh-keygen cannot read it" "ssh-ed25519 ${GOOD_BLOB%????????} damaged"
bad_case B13 "a tab between the fields" "character other than" "ssh-ed25519	$GOOD_BLOB tab"
bad_case B14 "a carriage return (Windows line end)" "line break" "$GOOD"$'\r'
bad_case B15 "a security-key type (sk-ssh-ed25519@openssh.com)" "first word is not" "sk-ssh-ed25519@openssh.com $GOOD_BLOB sk"
bad_case B16 "longer than 1024 characters" "longer than 1024" "$GOOD $(printf 'x%.0s' $(seq 1 1100))"
bad_case B17 "key data alone, without the type" "first word is not" "$GOOD_BLOB"
"$D" rm -f -v tvbad >/dev/null 2>&1

cleanup
left=$("$D" ps -a --filter name=tv --format "{{.Names}}")
VOLS_AFTER=$("$D" volume ls -q | sort)
check T33 "test containers and volumes removed (no tv container; volume list as before the run)" -- test -z "$left" -a "$VOLS_BEFORE" = "$VOLS_AFTER"
printf 'TOTAL PASS=%s FAIL=%s\n' "$PASS" "$FAIL" | tee -a "$OUT"
