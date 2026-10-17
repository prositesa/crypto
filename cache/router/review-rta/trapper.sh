#!/bin/sh
# writes /data/got-<name> when it receives SIGTERM, SIGINT or SIGHUP
n=$1
for s in TERM INT HUP; do trap "echo $s > /data/got-$n-$s; exit 0" $s; done
echo started > /data/started-$n
while :; do sleep 0.2; done
