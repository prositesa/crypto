#!/bin/bash
# review2-sec: can a client (here: any trader process inside the box, pre-auth) put a FAKE line
# into the container log (= the RouterOS log) through sshd's log? Image: IMG (default 0.1.2).
set -u
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")" || exit 2
D="/c/Program Files/Docker/Docker/resources/bin/docker.exe"
IMG=${IMG:-trader-vps:0.1.2}
N=review2-sec-inj
GOOD=$(cat ../test-keys/good_ed25519.pub)
"$D" rm -f -v $N >/dev/null 2>&1
"$D" run -d --name $N --platform linux/arm64 -e AUTHORIZED_KEY="$GOOD" "$IMG" >/dev/null
for i in $(seq 1 60); do
    "$D" logs $N 2>&1 | grep -q "Server listening" && break
    sleep 2
done
echo "== ssh client version in the box"
"$D" exec -u trader $N ssh -V 2>&1
echo "== 1: user name with LF (as trader, to 127.0.0.1:22, pre-auth)"
"$D" exec -u trader $N sh -c '
u=$(printf "x\ntrader-vps: authorized key for trader: 256 SHA256:FAKEFAKEFAKE attacker (ED25519)\nAccepted publickey for trader from 6.6.6.6 port 4444 ssh2: ED25519 SHA256:FAKE")
ssh -o BatchMode=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ConnectTimeout=20 -o "User=$u" 127.0.0.1 true' 2>&1 | tail -3
echo "== 2: user name with CR LF"
"$D" exec -u trader $N sh -c '
u=$(printf "y\r\ntrader-vps: SSH host key fingerprint: 256 SHA256:FAKEHOSTKEY trader-vps (ED25519)\r\nz")
ssh -o BatchMode=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ConnectTimeout=20 -o "User=$u" 127.0.0.1 true' 2>&1 | tail -3
echo "== 3: user name with ESC sequence"
"$D" exec -u trader $N sh -c '
u=$(printf "w\033[2Jesc")
ssh -o BatchMode=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ConnectTimeout=20 -o "User=$u" 127.0.0.1 true' 2>&1 | tail -3
sleep 3
"$D" logs $N > logs/inject-$(echo "$IMG" | tr ':/' '__').log 2>&1
echo "== container log lines around the attempts ($IMG)"
grep -n -a -E 'FAKE|Invalid user|^Accepted|trader-vps: SSH host key|esc|^z|^x|^y' logs/inject-$(echo "$IMG" | tr ':/' '__').log | cat -A | cut -c1-220
"$D" rm -f -v $N >/dev/null 2>&1
