# Router test containers trader-test2 / trader-test3: DRAFT kit for the user's RouterOS act

Status: DRAFT, NOT RUNNABLE YET. Built only from the description in AGENTS.md ("What is on the router").
Claude has no RouterOS access (only SSH into the containers) and RouterOS changes are the user's act.
Before any line of step 2 is run, the user runs step 1 and sends the output; Claude then replaces every
`<VERIFY: ...>` with the exact value from that output and removes this banner.

Measured headroom (2026-11-09 ~11:00 UTC, read-only from trader-vps): MemTotal 16409944 kB, MemAvailable
15644080 kB, trader-vps memory.current about 474 MB, load 0.12 on 14 visible CPUs, /data nvme 683 GB free.
Root (Codex) must first agree and adapt scripts/linux_gate.py to a closed target choice (one lock and one
/data/test-venv per container); until then the new containers stay unused.

## Step 1: read only (the user runs, sends the output; no secrets in it)

    /container print detail where name=trader-test
    /container mounts print
    /interface veth print
    /ip firewall filter print where chain=forward

## Step 2: create (only after Claude filled every VERIFY from step 1)

    # veth, same bridge as trader-test
    /interface/veth/add name=<VERIFY: naming like trader-test's veth>-2 address=172.31.0.4/24 gateway=172.31.0.1
    /interface/veth/add name=<VERIFY>-3 address=172.31.0.5/24 gateway=172.31.0.1
    /interface/bridge/port/add bridge=br-vps interface=<VERIFY>-2
    /interface/bridge/port/add bridge=br-vps interface=<VERIFY>-3

    # mounts, mirroring trader-test's three (home, data, sshkeys) under nvme1/test2 and nvme1/test3
    # <VERIFY: 'list=' (mountlists, RouterOS 7.20+) or 'name=' as trader-test's mounts print shows>
    /container/mounts/add list=MOUNT_TEST2 src=nvme1/test2/home dst=/home/trader
    /container/mounts/add list=MOUNT_TEST2 src=nvme1/test2/data dst=/data
    /container/mounts/add list=MOUNT_TEST2 src=nvme1/test2/sshkeys dst=/etc/ssh/keys
    (same three for MOUNT_TEST3 under nvme1/test3)

    # containers from the SAME test-only image file, never trader-vps's image
    /container/add file=nvme1/trader-test-0.1.3-arm64.tar interface=<VERIFY>-2 \
        root-dir=nvme1/test2/root mountlists=MOUNT_TEST2 name=trader-test2 hostname=trader-test2 \
        start-on-boot=no logging=yes memory-max=4G <VERIFY: every other property copied from trader-test,
        layer dir included>
    (same for trader-test3 with nvme1/test3, MOUNT_TEST3, 172.31.0.5)

    # SSH key for the agent: <VERIFY: how trader-test's sshkeys mount got its authorized key; copy ONLY the
    # public authorized key file, never a private key; each container makes its own host key on first start>

    # firewall: widen ONLY the existing laptop->container tcp/22 accept rule from .2-.3 to .2-.5
    /ip firewall filter set [find where chain=forward and dst-address="<VERIFY: exact current range>"] \
        dst-address=172.31.0.2-172.31.0.5

    /container/start [find where name=trader-test2]
    /container/start [find where name=trader-test3]

## Step 3: Claude's checks after the user's act (read only)

- ssh root@172.31.0.4 / .5 with the agent key answers; uname -m aarch64; Python 3.14.8; no trader-vps data.
- One small router-pytest per container through the adapted linux_gate (Root's lease) as a measured probe;
  then one parallel probe across containers to measure NVMe fsync contention before regular use.
