#!/bin/sh
# review2-rt: sshin.sh NAME [ssh args...]: ssh as trader into the simulated container, from
# inside its network namespace (loopback brought up first by the VM's native ip).
name=$1; shift
N="/hostusr/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2 --library-path /hostusr/lib/x86_64-linux-gnu"
pid1=$(cat /sim/run/$name.pid1)
$N /hostusr/bin/nsenter -t "$pid1" -n -- $N /hostusr/bin/ip link set lo up 2>/dev/null
exec $N /hostusr/bin/nsenter -t "$pid1" -n -- ssh -p 22 -o BatchMode=yes -o IdentitiesOnly=yes \
    -o UserKnownHostsFile=/dev/null -o StrictHostKeyChecking=no -o ConnectTimeout=20 \
    -o LogLevel=ERROR -i /sim/bin/k trader@127.0.0.1 "$@"
