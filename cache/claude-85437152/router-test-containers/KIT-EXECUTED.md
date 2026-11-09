# trader-test2 / trader-test3: the user's RouterOS act as executed (2026-11-09 ~14:00 UTC)

Built by Claude from the user's printed config of trader-test (container print detail, mounts, veth, forward
filter); executed by the user at the RouterOS terminal (RouterOS 7.25); every command returned without error.
Claude ran none of it (no RouterOS access). Supersedes KIT-DRAFT.md.

Pre-check: `/interface veth print detail` showed only veth-test 172.31.0.3/24 gw 172.31.0.1 and veth-vps
172.31.0.2/24 gw 172.31.0.1; .4 and .5 were free.

    /interface veth add name=veth-test2 address=172.31.0.4/24 gateway=[/interface veth get veth-test gateway] comment="trader: test runner 2"
    /interface bridge port add bridge=[/interface bridge port get [find where interface=veth-test] bridge] interface=veth-test2
    /container envs add list=test2 key=AUTHORIZED_KEY value=[/container envs get [find where list="test" and key="AUTHORIZED_KEY"] value]
    /container envs add list=test2 key=HOSTNAME value=trader-test2
    /container mounts add list=test2 src=/nvme1/test2/home dst=/home/trader
    /container mounts add list=test2 src=/nvme1/test2/data dst=/data
    /container mounts add list=test2 src=/nvme1/test2/sshkeys dst=/etc/ssh/keys
    /container add file=nvme1/trader-test-0.1.3-arm64.tar interface=veth-test2 envlists=test2 mountlists=test2 root-dir=/nvme1/test2/root layer-dir=/nvme1/test2/layers hostname=trader-test2 name=trader-test2 logging=no start-on-boot=no memory-high=3584M memory-max=4G
    (the same for trader-test3: veth-test3 172.31.0.5/24, envs/mounts list test3, /nvme1/test3/{home,data,sshkeys,root,layers}, hostname trader-test3)
    /ip firewall filter set [find where comment="VPS: SSH from the laptop only"] dst-address=172.31.0.2-172.31.0.5
    /container start [find where name="trader-test2"]
    /container start [find where name="trader-test3"]

Result: both containers extracted from the same TEST-ONLY image file, then RUNNING. trader-test (6 GiB, unchanged)
and trader-vps untouched. The forward accept rule 'VPS: SSH from the laptop only' (src 192.168.0.100, tcp/22) was
172.31.0.2/31 and is now 172.31.0.2-172.31.0.5; every other filter rule unchanged.

Laptop check, no login (2026-11-09): Test-NetConnection 172.31.0.4:22 True, 172.31.0.5:22 True.
Not yet done: hostname/root/image identity (the runner's own checks on its first governed run), the closed target
selector in scripts/linux_gate.py (branch claude/p6-router-targets, Root's release), and Root's conditions: at most
2 simultaneous native jobs at first; a 3rd only after a measured parallel probe (host RAM, fsync/SQLite waits,
OOM, max RSS, cleanup).
