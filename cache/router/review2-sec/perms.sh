#!/bin/bash
# review2-sec, defensive checks (IMG default 0.1.2):
#  A) at runtime, can the trader account modify the key path, the key file, the host key,
#     or write into the log FIFO / its directory? (All must be "no".)
#  B) ordering: the owner/mode repair log lines all appear BEFORE "Server listening"
#     (so no trader login can run during the repair phase).
#  C) who writes the FIFO, and what owns/modes the work dir and FIFO.
set -u
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")" || exit 2
D="/c/Program Files/Docker/Docker/resources/bin/docker.exe"
IMG=${IMG:-trader-vps:0.1.2}
N=review2-sec-perms
GOOD=$(cat ../test-keys/good_ed25519.pub)
"$D" rm -f -v $N >/dev/null 2>&1
"$D" run -d --name $N --platform linux/arm64 -e AUTHORIZED_KEY="$GOOD" "$IMG" >/dev/null
for i in $(seq 1 60); do "$D" logs $N 2>&1 | grep -q "Server listening" && break; sleep 2; done

echo "== A) trader's view of the key path and log plumbing"
"$D" exec -u trader $N sh -c '
set +e
for p in / /etc /etc/ssh /etc/ssh/authorized_keys /etc/ssh/authorized_keys/trader /etc/ssh/keys /etc/ssh/keys/ssh_host_ed25519_key /run/trader-vps /run/trader-vps/sshd-log /run/sshd; do
  w=no; test -w "$p" && w=YES-WRITABLE
  printf "%-42s owner=%s mode=%s trader-writable=%s\n" "$p" "$(stat -c %U "$p" 2>/dev/null||echo ?)" "$(stat -c %a "$p" 2>/dev/null||echo ?)" "$w"
done
echo "-- try to append a fake line to the log FIFO as trader:"
( echo "trader-vps: FAKE injected by trader" > /run/trader-vps/sshd-log ) 2>&1 || echo "  blocked (cannot open FIFO)"
echo "-- try to overwrite the authorized key file as trader:"
( echo "ssh-ed25519 AAAAATTACKER evil" > /etc/ssh/authorized_keys/trader ) 2>&1 || echo "  blocked"
echo "-- try to drop a second key file as trader:"
( echo x > /etc/ssh/authorized_keys/root ) 2>&1 || echo "  blocked"
'
echo
echo "== B) ordering in the container log (repair lines must precede Server listening)"
"$D" logs $N 2>&1 | grep -n -E 'owner and mode set to|key path checked|Server listening|authorized key for trader' | head -40
echo
echo "== C) FIFO writer identity"
"$D" exec $N sh -c 'ls -l /proc/*/fd 2>/dev/null | grep -i sshd-log; echo "--- pid1 comm:"; cat /proc/1/comm; echo "--- processes:"; ps -eo pid,user,comm 2>/dev/null || cat /proc/[0-9]*/comm'
"$D" logs $N > logs/perms-$(echo "$IMG" | tr ':/' '__').log 2>&1
"$D" rm -f -v $N >/dev/null 2>&1
