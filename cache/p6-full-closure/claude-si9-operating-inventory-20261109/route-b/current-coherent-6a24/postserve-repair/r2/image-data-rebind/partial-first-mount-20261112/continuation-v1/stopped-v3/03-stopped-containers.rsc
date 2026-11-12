{
  :local expectedMounts "#*24|si9b-fresh|/nvme1/test/data/si9b/fresh/si|/data/si|rw##*25|si9b-fresh|/nvme1/test/data/si9b/fresh/out|/data/si-out|rw##*26|si9b-fresh|/nvme1/test/data/si9b/tool|/mnt/si9b-tool|ro##*32|si9b-sb|/nvme1/test/data/si9b/sb|/data/sb|rw##*33|si9b-sb|/nvme1/test/data/si9b/ws-out|/data/si-out|ro##*34|si9b-sb|/nvme1/test/data/si9b/oldvault|/mnt/oldvault|ro##*35|si9b-sb|/nvme1/test/data/si9b/link-sbox|/run/trader-sbox|rw##*36|si9b-sb|/nvme1/test/data/si9b/link-attest|/run/trader-attest|rw##*37|si9b-sb|/nvme1/test/data/si9b/tool|/mnt/si9b-tool|ro##*2C|si9b-sbrw|/nvme1/test/data/si9b/sb|/data/sb|rw##*2D|si9b-sbrw|/nvme1/test/data/si9b/ws-out|/data/si-out|rw##*2E|si9b-sbrw|/nvme1/test/data/si9b/oldvault|/mnt/oldvault|ro##*2F|si9b-sbrw|/nvme1/test/data/si9b/link-sbox|/run/trader-sbox|rw##*30|si9b-sbrw|/nvme1/test/data/si9b/link-attest|/run/trader-attest|rw##*31|si9b-sbrw|/nvme1/test/data/si9b/tool|/mnt/si9b-tool|ro##*27|si9b-sbun|/nvme1/test/data/si9b/ws-out|/data/si-out|ro##*28|si9b-sbun|/nvme1/test/data/si9b/oldvault|/mnt/oldvault|ro##*29|si9b-sbun|/nvme1/test/data/si9b/link-sbox|/run/trader-sbox|rw##*2A|si9b-sbun|/nvme1/test/data/si9b/link-attest|/run/trader-attest|rw##*2B|si9b-sbun|/nvme1/test/data/si9b/tool|/mnt/si9b-tool|ro##*18|si9b-v2a|/nvme1/test/data/si9b/wsx-si|/data/si|rw##*19|si9b-v2a|/nvme1/test/data/si9b/tool|/mnt/si9b-tool|ro##*1A|si9b-v2b|/nvme1/test/data/si9b/wsx-si|/data/si|rw##*1B|si9b-v2b|/nvme1/test/data/si9b/wsx-si/nest|/data/si-out|rw##*1C|si9b-v2b|/nvme1/test/data/si9b/tool|/mnt/si9b-tool|ro##*1D|si9b-v2c|/nvme1/test/data/si9b/wsx-si|/data/si|rw##*1E|si9b-v2c|/nvme1/test/data/si9b/wsx-out|/data/si-out|ro##*1F|si9b-v2c|/nvme1/test/data/si9b/tool|/mnt/si9b-tool|ro##*20|si9b-v2d|/nvme1/test/data/si9b/wsx-si|/data/si|rw##*21|si9b-v2d|/nvme1/test/data/si9b/wsx-out|/data/si-out|rw##*22|si9b-v2d|/nvme1/test/data/si9b/wsx-sb|/data/sb|rw##*23|si9b-v2d|/nvme1/test/data/si9b/tool|/mnt/si9b-tool|ro##*F|si9b-ws|/nvme1/test/data/si9b/ws-si|/data/si|rw##*10|si9b-ws|/nvme1/test/data/si9b/ws-out|/data/si-out|rw##*11|si9b-ws|/nvme1/test/data/si9b/tool|/mnt/si9b-tool|ro##*12|si9b-ws3|/nvme1/test/data/si9b/ws-si2|/data/si|rw##*13|si9b-ws3|/nvme1/test/data/si9b/ws-out|/data/si-out|rw##*14|si9b-ws3|/nvme1/test/data/si9b/tool|/mnt/si9b-tool|ro##*15|si9b-wsxpos|/nvme1/test/data/si9b/wsx-pos-si|/data/si|rw##*16|si9b-wsxpos|/nvme1/test/data/si9b/wsx-pos-out|/data/si-out|rw##*17|si9b-wsxpos|/nvme1/test/data/si9b/tool|/mnt/si9b-tool|ro#"
  :if ([:len [/container/mounts/find where list~"^si9b-"]] != 41) do={ :error "SI9B_MOUNT_LEASE_CHANGED" }
  :foreach m in=[/container/mounts/find where list~"^si9b-"] do={
    :local row ("#" . [:tostr $m] . "|" . [/container/mounts/get $m list] . "|" . [/container/mounts/get $m src] . "|" . [/container/mounts/get $m dst] . "|" . [/container/mounts/get $m mode] . "#")
    :if ([:typeof [:find $expectedMounts $row -1]] = "nil") do={ :error "SI9B_MOUNT_ID_OR_TUPLE_CHANGED" }
  }
  :local expectedContainers "#*1|trader-vps|veth-vps|vps|vps|/nvme1/vps/root|/nvme1/containers/layers##*4|trader-test|veth-test|test|test|/nvme1/test/root2|/nvme1/test/layers2##*9|trader-test2|veth-test2|test2|test2|/nvme1/test2/root|/nvme1/test2/layers##*A|trader-test3|veth-test3|test3|test3|/nvme1/test3/root|/nvme1/test3/layers#"
  :if ([:len [/container/find]] != 4) do={ :error "SI9B_ORIGINAL_CONTAINER_SET_CHANGED" }
  :foreach c in=[/container/find] do={
    :local row ("#" . [:tostr $c] . "|" . [/container/get $c name] . "|" . [/container/get $c interface] . "|" . [:tostr [/container/get $c envlists]] . "|" . [:tostr [/container/get $c mountlists]] . "|" . [/container/get $c root-dir] . "|" . [/container/get $c layer-dir] . "#")
    :if ([:typeof [:find $expectedContainers $row -1]] = "nil") do={ :error "SI9B_ORIGINAL_CONTAINER_ID_OR_CONFIG_CHANGED" }
  }
  :if ([:len [/interface/veth/find where name~"^veth-si9b-"]] != 4) do={ :error "SI9B_VETH_SET_CHANGED" }
  :if ([:len [/interface/veth/find where address~"^172\\.31\\.8\\."]] != 4) do={ :error "SI9B_SUBNET_VETH_SET_CHANGED" }
  :local si9bVethId [/interface/veth/find where name="veth-si9b-ws"]
  :if ([:tostr $si9bVethId] != "*196") do={ :error "SI9B_VETH_ID_CHANGED" }
  :if ([:tostr [/interface/veth/get $si9bVethId address]] != "172.31.8.2/24") do={ :error "SI9B_VETH_CONFIG_CHANGED" }
  :if ([:tostr [/interface/veth/get $si9bVethId gateway]] != "172.31.8.1") do={ :error "SI9B_VETH_CONFIG_CHANGED" }
  :if ([:tostr [/interface/veth/get $si9bVethId comment]] != "trader:SI9B:9d92eeda:ws") do={ :error "SI9B_VETH_CONFIG_CHANGED" }
  :set si9bVethId [/interface/veth/find where name="veth-si9b-wsx"]
  :if ([:tostr $si9bVethId] != "*197") do={ :error "SI9B_VETH_ID_CHANGED" }
  :if ([:tostr [/interface/veth/get $si9bVethId address]] != "172.31.8.3/24") do={ :error "SI9B_VETH_CONFIG_CHANGED" }
  :if ([:tostr [/interface/veth/get $si9bVethId gateway]] != "172.31.8.1") do={ :error "SI9B_VETH_CONFIG_CHANGED" }
  :if ([:tostr [/interface/veth/get $si9bVethId comment]] != "trader:SI9B:9d92eeda:wsx") do={ :error "SI9B_VETH_CONFIG_CHANGED" }
  :set si9bVethId [/interface/veth/find where name="veth-si9b-sbox"]
  :if ([:tostr $si9bVethId] != "*198") do={ :error "SI9B_VETH_ID_CHANGED" }
  :if ([:tostr [/interface/veth/get $si9bVethId address]] != "172.31.8.4/24") do={ :error "SI9B_VETH_CONFIG_CHANGED" }
  :if ([:tostr [/interface/veth/get $si9bVethId gateway]] != "172.31.8.1") do={ :error "SI9B_VETH_CONFIG_CHANGED" }
  :if ([:tostr [/interface/veth/get $si9bVethId comment]] != "trader:SI9B:9d92eeda:sbox") do={ :error "SI9B_VETH_CONFIG_CHANGED" }
  :set si9bVethId [/interface/veth/find where name="veth-si9b-probe"]
  :if ([:tostr $si9bVethId] != "*199") do={ :error "SI9B_VETH_ID_CHANGED" }
  :if ([:tostr [/interface/veth/get $si9bVethId address]] != "172.31.8.5/24") do={ :error "SI9B_VETH_CONFIG_CHANGED" }
  :if ([:tostr [/interface/veth/get $si9bVethId gateway]] != "172.31.8.1") do={ :error "SI9B_VETH_CONFIG_CHANGED" }
  :if ([:tostr [/interface/veth/get $si9bVethId comment]] != "trader:SI9B:9d92eeda:probe") do={ :error "SI9B_VETH_CONFIG_CHANGED" }
  :if ([:len [/container/envs/find where list~"^si9b-"]] != 5) do={ :error "SI9B_ENV_SET_CHANGED" }
  :local si9bEnvId [/container/envs/find where list="si9b-ws" and key="ROLE"]
  :if ([:tostr $si9bEnvId] != "*7") do={ :error "SI9B_ENV_ID_CHANGED" }
  :if ([/container/envs/get $si9bEnvId value] != "workshop") do={ :error "SI9B_PUBLIC_ENV_FIXTURE_CHANGED" }
  :set si9bEnvId [/container/envs/find where list="si9b-wsk" and key="ROLE"]
  :if ([:tostr $si9bEnvId] != "*8") do={ :error "SI9B_ENV_ID_CHANGED" }
  :if ([/container/envs/get $si9bEnvId value] != "workshop") do={ :error "SI9B_PUBLIC_ENV_FIXTURE_CHANGED" }
  :set si9bEnvId [/container/envs/find where list="si9b-wsk" and key="TRADER_VAULT_KEY"]
  :if ([:tostr $si9bEnvId] != "*9") do={ :error "SI9B_ENV_ID_CHANGED" }
  :if ([/container/envs/get $si9bEnvId value] != "PUBLIC-SI9-ROUTE-B-NOT-A-KEY") do={ :error "SI9B_PUBLIC_ENV_FIXTURE_CHANGED" }
  :set si9bEnvId [/container/envs/find where list="si9b-sbox" and key="ROLE"]
  :if ([:tostr $si9bEnvId] != "*A") do={ :error "SI9B_ENV_ID_CHANGED" }
  :if ([/container/envs/get $si9bEnvId value] != "sbox") do={ :error "SI9B_PUBLIC_ENV_FIXTURE_CHANGED" }
  :set si9bEnvId [/container/envs/find where list="si9b-sbox" and key="TRADER_VAULT_KEY"]
  :if ([:tostr $si9bEnvId] != "*B") do={ :error "SI9B_ENV_ID_CHANGED" }
  :if ([/container/envs/get $si9bEnvId value] != "tvk1.AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8.q9BdXA") do={ :error "SI9B_PUBLIC_ENV_FIXTURE_CHANGED" }
  :if ([:len [/interface/bridge/port/find where interface~"^veth-si9b-"]] != 0) do={ :error "SI9B_VETH_BRIDGED" }
  :if ([:len [/interface/list/member/find where interface~"^veth-si9b-"]] != 0) do={ :error "SI9B_VETH_LISTED" }
  :if ([:len [/ip/address/find where address~"^172\\.31\\.8\\."]] != 0) do={ :error "SI9B_HOST_SUBNET_PRESENT" }
  :if ([:len [/ip/route/find where dst-address~"^172\\.31\\.8\\."]] != 0) do={ :error "SI9B_SUBNET_ROUTE_PRESENT" }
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
  :if ([:len [/file/find where (name="nvme1/test/data/si9b-9d92eeda/ws/rootfs" or name="/nvme1/test/data/si9b-9d92eeda/ws/rootfs")]] != 0) do={ :error "SI9B_EXTRACTION_LEAF_ALREADY_EXISTS ws" }
  :if ([:len [/file/find where (name="nvme1/test/data/si9b-9d92eeda/wsx/rootfs" or name="/nvme1/test/data/si9b-9d92eeda/wsx/rootfs")]] != 0) do={ :error "SI9B_EXTRACTION_LEAF_ALREADY_EXISTS wsx" }
  :if ([:len [/file/find where (name="nvme1/test/data/si9b-9d92eeda/sbox/rootfs" or name="/nvme1/test/data/si9b-9d92eeda/sbox/rootfs")]] != 0) do={ :error "SI9B_EXTRACTION_LEAF_ALREADY_EXISTS sbox" }
  :if ([:len [/file/find where (name="nvme1/test/data/si9b-9d92eeda/probe/rootfs" or name="/nvme1/test/data/si9b-9d92eeda/probe/rootfs")]] != 0) do={ :error "SI9B_EXTRACTION_LEAF_ALREADY_EXISTS probe" }
  /container/add file=nvme1/trader-vps-si9b-9d92eeda-arm64.tar interface=veth-si9b-ws envlists=si9b-ws mountlists=si9b-ws root-dir=nvme1/test/data/si9b-9d92eeda/ws/rootfs layer-dir=nvme1/test/data/si9b-9d92eeda/layers name=trader-si9b-ws hostname=trader-si9b-ws logging=yes start-on-boot=no restart-policy=no privileged=no memory-high=768M memory-max=1G
  /container/add file=nvme1/trader-vps-si9b-9d92eeda-arm64.tar interface=veth-si9b-wsx envlists=si9b-ws mountlists=si9b-wsxpos root-dir=nvme1/test/data/si9b-9d92eeda/wsx/rootfs layer-dir=nvme1/test/data/si9b-9d92eeda/layers name=trader-si9b-wsx hostname=trader-si9b-wsx logging=yes start-on-boot=no restart-policy=no privileged=no memory-high=768M memory-max=1G
  /container/add file=nvme1/trader-vps-si9b-9d92eeda-arm64.tar interface=veth-si9b-sbox envlists=si9b-sbox mountlists=si9b-sbun root-dir=nvme1/test/data/si9b-9d92eeda/sbox/rootfs layer-dir=nvme1/test/data/si9b-9d92eeda/layers name=trader-si9b-sbox hostname=trader-si9b-sbox logging=yes start-on-boot=no restart-policy=no privileged=no memory-high=768M memory-max=1G
  /container/add file=nvme1/trader-vps-si9b-9d92eeda-arm64.tar interface=veth-si9b-probe mountlists=si9b-ws root-dir=nvme1/test/data/si9b-9d92eeda/probe/rootfs layer-dir=nvme1/test/data/si9b-9d92eeda/layers name=trader-si9b-probe hostname=trader-si9b-probe logging=yes start-on-boot=no restart-policy=no privileged=no entrypoint="/bin/sh" cmd="/mnt/si9b-tool/probe.sh" healthcheck-cmd="/mnt/si9b-tool/hc.sh" healthcheck-interval=10s healthcheck-timeout=5s healthcheck-retries=3 healthcheck-start-period=0s stop-on-unhealthy=no memory-high=192M memory-max=256M
  :log info "SI9B-MARK 9d92eeda U1 created"
  :put "SI9B_CREATED_NOT_STARTED run 9d92eeda: wait until all four trader-si9b containers show stopped, then send the transcript"
}
