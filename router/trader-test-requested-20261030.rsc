/interface/veth/add name=veth-test address=172.31.0.3/24 gateway=172.31.0.1 comment="trader: test runner"
/interface/bridge/port/add bridge=br-vps interface=veth-test
/container/mounts/add list=test src=nvme1/test/home dst=/home/trader
/container/mounts/add list=test src=nvme1/test/data dst=/data
/container/mounts/add list=test src=nvme1/test/sshkeys dst=/etc/ssh/keys
/container/envs/add list=test key=AUTHORIZED_KEY value="ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIM/2Dzm8DoAc2ntoJsJQZDRExcP1olcM9OqHO1C+4ikJ"
/container/add file=nvme1/trader-vps-0.1.2-arm64.tar interface=veth-test root-dir=nvme1/test/root mountlists=test envlists=test name=trader-test hostname=trader-test logging=no start-on-boot=no restart-policy=no cpu-list=2-15 memory-high=5368709120 memory-max=6442450944
/ip/firewall/filter/set [find chain=forward dst-address=172.31.0.2 dst-port=22] dst-address=172.31.0.2-172.31.0.3
