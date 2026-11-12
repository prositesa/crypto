{
  :if ([:len [/container/mounts/find where list~"^si9b-"]] != 0) do={ :error "SI9B_MOUNT_STATE_CHANGED" }
  :foreach c in=[/container/find] do={
    :if ([:typeof [:find [:tostr [/container/get $c mountlists]] "si9b-" -1]] != "nil") do={ :error "SI9B_MOUNT_LIST_ALREADY_USED" }
  }
  :local p [/file/find where (name="nvme1/test/data/si9b/ws-si" or name="/nvme1/test/data/si9b/ws-si")]
  :if ([:len $p] != 1) do={ :error "SI9B_SOURCE_NOT_UNIQUE" }
  :if ([/file/get $p type] != "directory") do={ :error "SI9B_SOURCE_NOT_DIRECTORY" }
  /container/mounts/add list=si9b-ws src=nvme1/test/data/si9b/ws-si dst=/data/si mode=rw
  :put ("SI9B_FIRST_MOUNT_ID=" . [:tostr [/container/mounts/find where list="si9b-ws" and dst="/data/si"]])
}
