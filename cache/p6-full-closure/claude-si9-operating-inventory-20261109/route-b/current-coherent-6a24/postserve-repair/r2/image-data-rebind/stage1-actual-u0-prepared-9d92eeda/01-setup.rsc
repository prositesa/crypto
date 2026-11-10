{
# SI9 ROUTE B TEST ONLY, run 9d92eeda. HUMAN execution. Never trader-vps, trader-test(2/3), br-vps, firewall or scripts.
# Import WITHOUT verbose=yes: this file holds the public test env values (never echoed). Run only after the exact-size image copy (U1).
:foreach n in={"trader-si9b-ws";"trader-si9b-wsx";"trader-si9b-sbox";"trader-si9b-probe"} do={ :if ([:len [/container/find where name=$n]] != 0) do={ :error ("SI9B_NAME_COLLISION " . $n) } }
:foreach n in={"veth-si9b-ws";"veth-si9b-wsx";"veth-si9b-sbox";"veth-si9b-probe"} do={ :if ([:len [/interface/find where name=$n]] != 0) do={ :error ("SI9B_IFACE_COLLISION " . $n) } }
:if ([:len [/interface/veth/find where address~"^172\\.31\\.8\\."]] != 0) do={ :error "SI9B_SUBNET_COLLISION" }
:if ([:len [/container/mounts/find where list~"^si9b-"]] != 0) do={ :error "SI9B_MOUNT_COLLISION" }
:if ([:len [/container/envs/find where list~"^si9b-"]] != 0) do={ :error "SI9B_ENV_COLLISION" }
:if ([:len [/file/find where (name="nvme1/test/si9b-9d92eeda" or name="/nvme1/test/si9b-9d92eeda")]] != 0) do={ :error "SI9B_RUN_DIR_EXISTS_PRESERVE_IT" }
:local prepared [/file/find where (name="nvme1/test/data/si9b-9d92eeda" or name="/nvme1/test/data/si9b-9d92eeda")]
:if ([:len $prepared] != 1) do={ :error "SI9B_PREPARED_RUN_DIR_REQUIRED" }
:if ([/file/get $prepared type] != "directory") do={ :error "SI9B_PREPARED_RUN_DIR_REQUIRED" }
:local tar [/file/find where (name="nvme1/trader-vps-si9b-9d92eeda-arm64.tar" or name="/nvme1/trader-vps-si9b-9d92eeda-arm64.tar")]
:if ([:len $tar] != 1) do={ :error "SI9B_COPY_EXACT_IMAGE_FIRST" }
:if ([/file/get $tar size] != 168741376) do={ :error "SI9B_IMAGE_SIZE_REFUSED" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b-9d92eeda" or name="/nvme1/test/data/si9b-9d92eeda")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b-9d92eeda" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b-9d92eeda/layers" or name="/nvme1/test/data/si9b-9d92eeda/layers")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b-9d92eeda/layers" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b-9d92eeda/probe" or name="/nvme1/test/data/si9b-9d92eeda/probe")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b-9d92eeda/probe" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b-9d92eeda/sbox" or name="/nvme1/test/data/si9b-9d92eeda/sbox")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b-9d92eeda/sbox" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b-9d92eeda/ws" or name="/nvme1/test/data/si9b-9d92eeda/ws")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b-9d92eeda/ws" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b-9d92eeda/wsx" or name="/nvme1/test/data/si9b-9d92eeda/wsx")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b-9d92eeda/wsx" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/fresh" or name="/nvme1/test/data/si9b/fresh")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/fresh" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/fresh/out" or name="/nvme1/test/data/si9b/fresh/out")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/fresh/out" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/fresh/si" or name="/nvme1/test/data/si9b/fresh/si")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/fresh/si" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/link-attest" or name="/nvme1/test/data/si9b/link-attest")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/link-attest" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/link-sbox" or name="/nvme1/test/data/si9b/link-sbox")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/link-sbox" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/oldvault" or name="/nvme1/test/data/si9b/oldvault")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/oldvault" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/sb" or name="/nvme1/test/data/si9b/sb")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/sb" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/tool" or name="/nvme1/test/data/si9b/tool")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/tool" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/ws-out" or name="/nvme1/test/data/si9b/ws-out")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/ws-out" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/ws-si" or name="/nvme1/test/data/si9b/ws-si")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/ws-si" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/ws-si2" or name="/nvme1/test/data/si9b/ws-si2")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/ws-si2" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/wsx-out" or name="/nvme1/test/data/si9b/wsx-out")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/wsx-out" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/wsx-pos-out" or name="/nvme1/test/data/si9b/wsx-pos-out")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/wsx-pos-out" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/wsx-pos-si" or name="/nvme1/test/data/si9b/wsx-pos-si")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/wsx-pos-si" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/wsx-sb" or name="/nvme1/test/data/si9b/wsx-sb")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/wsx-sb" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/wsx-si" or name="/nvme1/test/data/si9b/wsx-si")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/wsx-si" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/wsx-si/nest" or name="/nvme1/test/data/si9b/wsx-si/nest")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/wsx-si/nest" }
/interface/veth/add name=veth-si9b-ws address=172.31.8.2/24 gateway=172.31.8.1 comment="trader:SI9B:9d92eeda:ws"
/interface/veth/add name=veth-si9b-wsx address=172.31.8.3/24 gateway=172.31.8.1 comment="trader:SI9B:9d92eeda:wsx"
/interface/veth/add name=veth-si9b-sbox address=172.31.8.4/24 gateway=172.31.8.1 comment="trader:SI9B:9d92eeda:sbox"
/interface/veth/add name=veth-si9b-probe address=172.31.8.5/24 gateway=172.31.8.1 comment="trader:SI9B:9d92eeda:probe"
/container/envs/add list=si9b-ws key=ROLE value=workshop
/container/envs/add list=si9b-wsk key=ROLE value=workshop
/container/envs/add list=si9b-wsk key=TRADER_VAULT_KEY value="PUBLIC-SI9-ROUTE-B-NOT-A-KEY"
/container/envs/add list=si9b-sbox key=ROLE value=sbox
/container/envs/add list=si9b-sbox key=TRADER_VAULT_KEY value="tvk1.AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8.q9BdXA"
:if ([:len [/file/find where (name="nvme1/test/data/si9b/fresh/out" or name="/nvme1/test/data/si9b/fresh/out")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/fresh/out" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/fresh/si" or name="/nvme1/test/data/si9b/fresh/si")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/fresh/si" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/link-attest" or name="/nvme1/test/data/si9b/link-attest")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/link-attest" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/link-sbox" or name="/nvme1/test/data/si9b/link-sbox")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/link-sbox" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/oldvault" or name="/nvme1/test/data/si9b/oldvault")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/oldvault" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/sb" or name="/nvme1/test/data/si9b/sb")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/sb" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/tool" or name="/nvme1/test/data/si9b/tool")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/tool" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/ws-out" or name="/nvme1/test/data/si9b/ws-out")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/ws-out" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/ws-si" or name="/nvme1/test/data/si9b/ws-si")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/ws-si" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/ws-si2" or name="/nvme1/test/data/si9b/ws-si2")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/ws-si2" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/wsx-out" or name="/nvme1/test/data/si9b/wsx-out")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/wsx-out" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/wsx-pos-out" or name="/nvme1/test/data/si9b/wsx-pos-out")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/wsx-pos-out" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/wsx-pos-si" or name="/nvme1/test/data/si9b/wsx-pos-si")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/wsx-pos-si" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/wsx-sb" or name="/nvme1/test/data/si9b/wsx-sb")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/wsx-sb" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/wsx-si" or name="/nvme1/test/data/si9b/wsx-si")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/wsx-si" }
:if ([:len [/file/find where (name="nvme1/test/data/si9b/wsx-si/nest" or name="/nvme1/test/data/si9b/wsx-si/nest")]] != 1) do={ :error "SI9B_LAYOUT_ABSENT nvme1/test/data/si9b/wsx-si/nest" }
/container/mounts/add list=si9b-ws src=nvme1/test/data/si9b/ws-si dst=/data/si mode=rw
/container/mounts/add list=si9b-ws src=nvme1/test/data/si9b/ws-out dst=/data/si-out mode=rw
/container/mounts/add list=si9b-ws src=nvme1/test/data/si9b/tool dst=/mnt/si9b-tool mode=ro
/container/mounts/add list=si9b-ws3 src=nvme1/test/data/si9b/ws-si2 dst=/data/si mode=rw
/container/mounts/add list=si9b-ws3 src=nvme1/test/data/si9b/ws-out dst=/data/si-out mode=rw
/container/mounts/add list=si9b-ws3 src=nvme1/test/data/si9b/tool dst=/mnt/si9b-tool mode=ro
/container/mounts/add list=si9b-wsxpos src=nvme1/test/data/si9b/wsx-pos-si dst=/data/si mode=rw
/container/mounts/add list=si9b-wsxpos src=nvme1/test/data/si9b/wsx-pos-out dst=/data/si-out mode=rw
/container/mounts/add list=si9b-wsxpos src=nvme1/test/data/si9b/tool dst=/mnt/si9b-tool mode=ro
/container/mounts/add list=si9b-v2a src=nvme1/test/data/si9b/wsx-si dst=/data/si mode=rw
/container/mounts/add list=si9b-v2a src=nvme1/test/data/si9b/tool dst=/mnt/si9b-tool mode=ro
/container/mounts/add list=si9b-v2b src=nvme1/test/data/si9b/wsx-si dst=/data/si mode=rw
/container/mounts/add list=si9b-v2b src=nvme1/test/data/si9b/wsx-si/nest dst=/data/si-out mode=rw
/container/mounts/add list=si9b-v2b src=nvme1/test/data/si9b/tool dst=/mnt/si9b-tool mode=ro
/container/mounts/add list=si9b-v2c src=nvme1/test/data/si9b/wsx-si dst=/data/si mode=rw
/container/mounts/add list=si9b-v2c src=nvme1/test/data/si9b/wsx-out dst=/data/si-out mode=ro
/container/mounts/add list=si9b-v2c src=nvme1/test/data/si9b/tool dst=/mnt/si9b-tool mode=ro
/container/mounts/add list=si9b-v2d src=nvme1/test/data/si9b/wsx-si dst=/data/si mode=rw
/container/mounts/add list=si9b-v2d src=nvme1/test/data/si9b/wsx-out dst=/data/si-out mode=rw
/container/mounts/add list=si9b-v2d src=nvme1/test/data/si9b/wsx-sb dst=/data/sb mode=rw
/container/mounts/add list=si9b-v2d src=nvme1/test/data/si9b/tool dst=/mnt/si9b-tool mode=ro
/container/mounts/add list=si9b-fresh src=nvme1/test/data/si9b/fresh/si dst=/data/si mode=rw
/container/mounts/add list=si9b-fresh src=nvme1/test/data/si9b/fresh/out dst=/data/si-out mode=rw
/container/mounts/add list=si9b-fresh src=nvme1/test/data/si9b/tool dst=/mnt/si9b-tool mode=ro
/container/mounts/add list=si9b-sbun src=nvme1/test/data/si9b/ws-out dst=/data/si-out mode=ro
/container/mounts/add list=si9b-sbun src=nvme1/test/data/si9b/oldvault dst=/mnt/oldvault mode=ro
/container/mounts/add list=si9b-sbun src=nvme1/test/data/si9b/link-sbox dst=/run/trader-sbox mode=rw
/container/mounts/add list=si9b-sbun src=nvme1/test/data/si9b/link-attest dst=/run/trader-attest mode=rw
/container/mounts/add list=si9b-sbun src=nvme1/test/data/si9b/tool dst=/mnt/si9b-tool mode=ro
/container/mounts/add list=si9b-sbrw src=nvme1/test/data/si9b/sb dst=/data/sb mode=rw
/container/mounts/add list=si9b-sbrw src=nvme1/test/data/si9b/ws-out dst=/data/si-out mode=rw
/container/mounts/add list=si9b-sbrw src=nvme1/test/data/si9b/oldvault dst=/mnt/oldvault mode=ro
/container/mounts/add list=si9b-sbrw src=nvme1/test/data/si9b/link-sbox dst=/run/trader-sbox mode=rw
/container/mounts/add list=si9b-sbrw src=nvme1/test/data/si9b/link-attest dst=/run/trader-attest mode=rw
/container/mounts/add list=si9b-sbrw src=nvme1/test/data/si9b/tool dst=/mnt/si9b-tool mode=ro
/container/mounts/add list=si9b-sb src=nvme1/test/data/si9b/sb dst=/data/sb mode=rw
/container/mounts/add list=si9b-sb src=nvme1/test/data/si9b/ws-out dst=/data/si-out mode=ro
/container/mounts/add list=si9b-sb src=nvme1/test/data/si9b/oldvault dst=/mnt/oldvault mode=ro
/container/mounts/add list=si9b-sb src=nvme1/test/data/si9b/link-sbox dst=/run/trader-sbox mode=rw
/container/mounts/add list=si9b-sb src=nvme1/test/data/si9b/link-attest dst=/run/trader-attest mode=rw
/container/mounts/add list=si9b-sb src=nvme1/test/data/si9b/tool dst=/mnt/si9b-tool mode=ro
/container/add file=nvme1/trader-vps-si9b-9d92eeda-arm64.tar interface=veth-si9b-ws envlists=si9b-ws mountlists=si9b-ws root-dir=nvme1/test/data/si9b-9d92eeda/ws layer-dir=nvme1/test/data/si9b-9d92eeda/layers name=trader-si9b-ws hostname=trader-si9b-ws logging=yes start-on-boot=no restart-policy=no privileged=no memory-high=768M memory-max=1G
/container/add file=nvme1/trader-vps-si9b-9d92eeda-arm64.tar interface=veth-si9b-wsx envlists=si9b-ws mountlists=si9b-wsxpos root-dir=nvme1/test/data/si9b-9d92eeda/wsx layer-dir=nvme1/test/data/si9b-9d92eeda/layers name=trader-si9b-wsx hostname=trader-si9b-wsx logging=yes start-on-boot=no restart-policy=no privileged=no memory-high=768M memory-max=1G
/container/add file=nvme1/trader-vps-si9b-9d92eeda-arm64.tar interface=veth-si9b-sbox envlists=si9b-sbox mountlists=si9b-sbun root-dir=nvme1/test/data/si9b-9d92eeda/sbox layer-dir=nvme1/test/data/si9b-9d92eeda/layers name=trader-si9b-sbox hostname=trader-si9b-sbox logging=yes start-on-boot=no restart-policy=no privileged=no memory-high=768M memory-max=1G
/container/add file=nvme1/trader-vps-si9b-9d92eeda-arm64.tar interface=veth-si9b-probe mountlists=si9b-ws root-dir=nvme1/test/data/si9b-9d92eeda/probe layer-dir=nvme1/test/data/si9b-9d92eeda/layers name=trader-si9b-probe hostname=trader-si9b-probe logging=yes start-on-boot=no restart-policy=no privileged=no entrypoint="/bin/sh" cmd="/mnt/si9b-tool/probe.sh" healthcheck-cmd="/mnt/si9b-tool/hc.sh" healthcheck-interval=10s healthcheck-timeout=5s healthcheck-retries=3 healthcheck-start-period=0s stop-on-unhealthy=no memory-high=192M memory-max=256M
:log info "SI9B-MARK 9d92eeda U1 created"
:put "SI9B_CREATED_NOT_STARTED run 9d92eeda: wait until all four trader-si9b containers show stopped, then send the transcript"
}
