{
# HUMAN rollback after p0a/p0b have stopped. Evidence/data/image retained. Never force-stops.
# RouterOS reports file paths with or without a leading "/" (run aab47684 finding D3).
:local a [/container/find where name="p0a"]
:if ([:len $a] > 1) do={ :error "P0_SERVER_NOT_UNIQUE" }
:if ([:len $a] = 1) do={
  :local root [/container/get $a root-dir]
  :if (($root != "nvme1/test/p0-1093ee8b/a") && ($root != "/nvme1/test/p0-1093ee8b/a")) do={ :error "P0_FOREIGN_ROOT_a" }
  /container/remove $a
}
:local b [/container/find where name="p0b"]
:if ([:len $b] > 1) do={ :error "P0_CLIENT_NOT_UNIQUE" }
:if ([:len $b] = 1) do={
  :local root [/container/get $b root-dir]
  :if (($root != "nvme1/test/p0-1093ee8b/b") && ($root != "/nvme1/test/p0-1093ee8b/b")) do={ :error "P0_FOREIGN_ROOT_b" }
  /container/remove $b
}
:if (([:len [/container/find where name="p0a"]] != 0) || ([:len [/container/find where name="p0b"]] != 0)) do={ :error "P0_WAIT_FOR_OWN_CONTAINER_REMOVAL_THEN_REPEAT" }
:if ([:len [/container/find where mountlists~"p0-1093ee8b"]] != 0) do={ :error "P0_MOUNT_STILL_REFERENCED" }
:local va [/interface/veth/find where name="veth-p0a"]
:if ([:len $va] = 1) do={
  :if ([/interface/veth/get $va comment] != "trader:P0:1093ee8b:a") do={ :error "P0_FOREIGN_INTERFACE_a" }
  /interface/veth/remove $va
}
:local vb [/interface/veth/find where name="veth-p0b"]
:if ([:len $vb] = 1) do={
  :if ([/interface/veth/get $vb comment] != "trader:P0:1093ee8b:b") do={ :error "P0_FOREIGN_INTERFACE_b" }
  /interface/veth/remove $vb
}
:local m [/container/mounts/find where list="p0-1093ee8b"]
:if ([:len $m] > 1) do={ :error "P0_MOUNT_NOT_UNIQUE" }
:if ([:len $m] = 1) do={
  :local s [/container/mounts/get $m src]
  :if ((($s != "nvme1/test/data/p0-1093ee8b") && ($s != "/nvme1/test/data/p0-1093ee8b")) || ([/container/mounts/get $m dst] != "/run/p0")) do={ :error "P0_FOREIGN_MOUNT" }
  /container/mounts/remove $m
}
:put "P0_OWN_CONFIG_REMOVED run 1093ee8b: receipts, root/layer directories and image retained"
}
