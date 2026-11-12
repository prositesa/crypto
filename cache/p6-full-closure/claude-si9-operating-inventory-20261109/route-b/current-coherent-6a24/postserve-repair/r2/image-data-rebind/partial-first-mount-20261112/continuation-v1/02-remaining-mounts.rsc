{
  :if ([:len [/container/mounts/find where list~"^si9b-"]] != 1) do={ :error "SI9B_MOUNT_LEASE_CHANGED" }
  :local first [/container/mounts/find where list="si9b-ws" and dst="/data/si"]
  :if ([:tostr $first] != "*F") do={ :error "SI9B_FIRST_MOUNT_ID_CHANGED" }
  :if ([/container/mounts/get $first src] != "/nvme1/test/data/si9b/ws-si") do={ :error "SI9B_FIRST_MOUNT_SOURCE_CHANGED" }
  :if ([/container/mounts/get $first mode] != "rw") do={ :error "SI9B_FIRST_MOUNT_MODE_CHANGED" }
  :foreach c in=[/container/find] do={
    :if ([:typeof [:find [:tostr [/container/get $c mountlists]] "si9b-" -1]] != "nil") do={ :error "SI9B_MOUNT_LIST_ALREADY_USED" }
  }
  :foreach n in={"trader-si9b-ws";"trader-si9b-wsx";"trader-si9b-sbox";"trader-si9b-probe"} do={ :if ([:len [/container/find where name=$n]] != 0) do={ :error "SI9B_TARGET_ALREADY_EXISTS" } }
  :foreach n in={"nvme1/test/data/si9b/ws-si";"nvme1/test/data/si9b/ws-out";"nvme1/test/data/si9b/tool";"nvme1/test/data/si9b/ws-si2";"nvme1/test/data/si9b/wsx-pos-si";"nvme1/test/data/si9b/wsx-pos-out";"nvme1/test/data/si9b/wsx-si";"nvme1/test/data/si9b/wsx-si/nest";"nvme1/test/data/si9b/wsx-out";"nvme1/test/data/si9b/wsx-sb";"nvme1/test/data/si9b/fresh/si";"nvme1/test/data/si9b/fresh/out";"nvme1/test/data/si9b/oldvault";"nvme1/test/data/si9b/link-sbox";"nvme1/test/data/si9b/link-attest";"nvme1/test/data/si9b/sb"} do={
    :local source [/file/find where (name=$n or name=("/" . $n))]
    :if ([:len $source] != 1) do={ :error ("SI9B_SOURCE_NOT_UNIQUE " . $n) }
    :if ([/file/get $source type] != "directory") do={ :error ("SI9B_SOURCE_NOT_DIRECTORY " . $n) }
  }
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
  :if ([:len [/container/mounts/find where list~"^si9b-"]] != 41) do={ :error "SI9B_EXPECTED_41_MOUNTS_HOLD" }
  :foreach m in=[/container/mounts/find where list~"^si9b-"] do={
    :put ("SI9B_M|" . [:tostr $m] . "|" . [/container/mounts/get $m list] . "|" . [/container/mounts/get $m src] . "|" . [/container/mounts/get $m dst] . "|" . [/container/mounts/get $m mode])
  }
  :put "SI9B_41_UNUSED_MOUNTS_OBSERVED_NO_CONTAINERS_CREATED"
}
