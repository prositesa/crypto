{
# P0 TEST ONLY, run 1093ee8b. HUMAN execution. Copy the exact image to nvme1/trader-p0-0.1.1-arm64.tar first.
# One block: /import gives each top-level line its own scope (run aab47684 finding D1).
# No bridge attachment, firewall, scheduler, existing container or key mount.
:if ([:len [/container/find where name="p0a"]] != 0) do={ :error "P0_NAME_COLLISION_p0a" }
:if ([:len [/container/find where name="p0b"]] != 0) do={ :error "P0_NAME_COLLISION_p0b" }
:if ([:len [/interface/find where name="veth-p0a"]] != 0) do={ :error "P0_IFACE_COLLISION_a" }
:if ([:len [/interface/find where name="veth-p0b"]] != 0) do={ :error "P0_IFACE_COLLISION_b" }
:if ([:len [/container/mounts/find where list="p0-1093ee8b"]] != 0) do={ :error "P0_MOUNT_COLLISION" }
:if ([:len [/file/find where name="nvme1/test/p0-1093ee8b"]] != 0) do={ :error "P0_ROOT_ALREADY_EXISTS_PRESERVE_IT" }
:if ([:len [/file/find where name="nvme1/test/data/p0-1093ee8b"]] != 0) do={ :error "P0_DATA_ALREADY_EXISTS_PRESERVE_IT" }
:local tar [/file/find where name="nvme1/trader-p0-0.1.1-arm64.tar"]
:if ([:len $tar] != 1) do={ :error "P0_COPY_EXACT_IMAGE_FIRST" }
:if ([/file/get $tar size] != 152995840) do={ :error "P0_IMAGE_SIZE_REFUSED" }
/file/add name="nvme1/test/p0-1093ee8b" type=directory
/file/add name="nvme1/test/data/p0-1093ee8b" type=directory
/interface/veth/add name=veth-p0a address=172.31.9.2/24 gateway=172.31.9.1 comment="trader:P0:1093ee8b:a"
/interface/veth/add name=veth-p0b address=172.31.9.3/24 gateway=172.31.9.1 comment="trader:P0:1093ee8b:b"
/container/mounts/add list=p0-1093ee8b src=nvme1/test/data/p0-1093ee8b dst=/run/p0
/container/add file=nvme1/trader-p0-0.1.1-arm64.tar interface=veth-p0a root-dir=nvme1/test/p0-1093ee8b/a layer-dir=nvme1/test/p0-1093ee8b/layers mountlists=p0-1093ee8b name=p0a hostname=p0a user="0:0" cmd=server logging=yes start-on-boot=no restart-policy=no privileged=no memory-high=134217728 memory-max=268435456
/container/add file=nvme1/trader-p0-0.1.1-arm64.tar interface=veth-p0b root-dir=nvme1/test/p0-1093ee8b/b layer-dir=nvme1/test/p0-1093ee8b/layers mountlists=p0-1093ee8b name=p0b hostname=p0b user="1000:1000" cmd=client logging=yes start-on-boot=no restart-policy=no privileged=no memory-high=134217728 memory-max=268435456
:put "P0_CREATED_NOT_STARTED run 1093ee8b: wait until both show stopped (S)"
}
