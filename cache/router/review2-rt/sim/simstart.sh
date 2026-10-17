#!/bin/sh
# review2-rt user-namespace simulation (runs as real root in the privileged helper rv2rt-h).
# simstart.sh NAME ROOTFS VOLDIR: starts the image's entrypoint as PID 1 of new user, mount,
# pid, net, uts and ipc namespaces, with the RouterOS uid and gid map "0 32768 1878523903"
# (inside 0 = outside 32768). The user namespace is created by native util-linux unshare of
# the Docker Desktop VM (qemu-user cannot create one: it is multi-threaded), run as outside
# uid 32768, so that after the map is written the process is root inside the namespace.
set -u
name=$1 root=$2 vol=$3
N="/hostusr/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2 --library-path /hostusr/lib/x86_64-linux-gnu"
run=/sim/run
mkdir -p $run
for f in log upid pid1 exit; do : > "$run/$name.$f"; done
key=$(cat /sim/bin/k.pub)
(
    # SIMSIG: the env option that sets the signal dispositions PID 1 inherits (default: INT and
    # QUIT back to the default, which a background job of a shell would otherwise ignore)
    # shellcheck disable=SC2086
    setpriv --reuid=32768 --regid=32768 --clear-groups -- env -i ${SIMSIG:---default-signal=INT,QUIT} \
        PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin TZ=UTC LANG=C.UTF-8 \
        PYTHONUTF8=1 AUTHORIZED_KEY="$key" SIMROOT="$root" SIMVOL="$vol" SIMCMD="${SIMCMD:-}" \
        $N /hostusr/bin/unshare --user --mount --pid --net --uts --ipc --fork \
        /bin/sh /sim/bin/inner.sh >> "$run/$name.log" 2>&1 &
    echo $! > "$run/$name.upid"
    wait $!
    echo "exit status $?" > "$run/$name.exit"
) &
i=0
while [ ! -s "$run/$name.upid" ]; do sleep 0.05; done
upid=$(cat "$run/$name.upid")
me=$(readlink /proc/self/ns/user)
while [ "$(readlink /proc/$upid/ns/user 2>/dev/null)" = "$me" ]; do
    i=$((i + 1)); [ $i -lt 400 ] || { echo "no user namespace"; exit 1; }
    sleep 0.05
done
echo "0 32768 1878523903" > /proc/$upid/uid_map
echo "0 32768 1878523903" > /proc/$upid/gid_map
i=0
while :; do
    pid1=$(cat /proc/$upid/task/$upid/children 2>/dev/null | tr -d ' ')
    [ -n "$pid1" ] && break
    i=$((i + 1)); [ $i -lt 400 ] || { echo "no PID 1"; exit 1; }
    sleep 0.05
done
echo "$pid1" > "$run/$name.pid1"
echo "started $name: unshare $upid, PID 1 outside $pid1, user ns $(readlink /proc/$upid/ns/user)"
