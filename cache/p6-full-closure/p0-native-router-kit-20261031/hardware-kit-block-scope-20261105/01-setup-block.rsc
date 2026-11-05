{
# P0 TEST ONLY. HUMAN execution. Upload the exact image to nvme1 first.
# No bridge attachment, firewall, scheduler, existing container or key mount.
:if ([:len [/container/find where name="p0a"]] != 0) do={ :error "P0_NAME_COLLISION_p0a" }
:if ([:len [/container/find where name="p0b"]] != 0) do={ :error "P0_NAME_COLLISION_p0b" }
:if ([:len [/interface/find where name="veth-p0a"]] != 0) do={ :error "P0_IFACE_COLLISION_a" }
:if ([:len [/interface/find where name="veth-p0b"]] != 0) do={ :error "P0_IFACE_COLLISION_b" }
:if ([:len [/container/mounts/find where list="p0-aab47684"]] != 0) do={ :error "P0_MOUNT_COLLISION" }
:if ([:len [/file/find where name="nvme1/test/p0"]] != 0) do={ :error "P0_ROOT_ALREADY_EXISTS_PRESERVE_IT" }
:if ([:len [/file/find where name="nvme1/test/data/p0"]] != 0) do={ :error "P0_DATA_ALREADY_EXISTS_PRESERVE_IT" }
:local tar [/file/find where name="nvme1/trader-p0-0.1.0-arm64.tar"]
:if ([:len $tar] != 1) do={ :error "P0_UPLOAD_EXACT_IMAGE_FIRST" }
:if ([/file/get $tar size] != 152995840) do={ :error "P0_IMAGE_SIZE_REFUSED" }
/file/add name="nvme1/test/p0" type=directory
/file/add name="nvme1/test/data/p0" type=directory
/interface/veth/add name=veth-p0a address=172.31.9.2/24 gateway=172.31.9.1 comment="trader:P0:aab47684:a"
/interface/veth/add name=veth-p0b address=172.31.9.3/24 gateway=172.31.9.1 comment="trader:P0:aab47684:b"
/container/mounts/add list=p0-aab47684 src=nvme1/test/data/p0 dst=/run/p0
/container/add file=nvme1/trader-p0-0.1.0-arm64.tar interface=veth-p0a root-dir=nvme1/test/p0/a layer-dir=nvme1/test/p0/layers mountlists=p0-aab47684 name=p0a hostname=p0a user="0:0" cmd=server logging=yes start-on-boot=no restart-policy=no privileged=no memory-high=134217728 memory-max=268435456
/container/add file=nvme1/trader-p0-0.1.0-arm64.tar interface=veth-p0b root-dir=nvme1/test/p0/b layer-dir=nvme1/test/p0/layers mountlists=p0-aab47684 name=p0b hostname=p0b user="1000:1000" cmd=client logging=yes start-on-boot=no restart-policy=no privileged=no memory-high=134217728 memory-max=268435456
:put "P0_CREATED_NOT_STARTED: wait until both imports show stopped, then follow RUNBOOK.txt"
}
