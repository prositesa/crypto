{
# SI9 ROUTE B TEST ONLY, run 52a28134, U9 second file. HUMAN execution only after the Root ACK of the final rendered kit; import verbose=yes.
# Only after 09-rollback.rsc printed SI9B_OWN_CONFIG_REMOVED run 52a28134 AND after the written Root disposition (Q15).
# B2-CLEAN1: the run directory (root-dirs and the shared layer-dir) is removed only when TWO complete censuses agree:
# no container of ANY name has a root-dir or layer-dir, and no mount row except the EXACT original test carrier has a src, that is equal to,
# under or above the run directory by whole path components (one leading slash is the only other accepted form; an
# empty or non-canonical path counts as a reference), the run directory is exactly one directory entry whose direct
# entries are only ws, wsx, sbox, probe and layers (made by its own four containers), and the entry is unchanged
# between the passes. Otherwise it is KEPT as explicit cleanup debt (an error word ending in _HELD); nothing is forced.
:if ([:len [/container/find where name~"^trader-si9b-"]] != 0) do={ :error "SI9B_CONTAINERS_STILL_PRESENT" }
:local carrier [/container/find where name="trader-test"]
:if (([:len $carrier] != 1) || ([:tostr $carrier] != <<VERIFY:CARRIER_CONTAINER_ID>>)) do={ :error "SI9B_CARRIER_CHANGED_HELD" }
:if (([/container/get $carrier root-dir] != <<VERIFY:CARRIER_ROOT>>) || ([/container/get $carrier mountlists] != <<VERIFY:CARRIER_LISTS>>) || ([<<VERIFY:CARRIER_IMAGE_GET:$carrier>>] != <<VERIFY:CARRIER_IMAGE>>)) do={ :error "SI9B_CARRIER_CHANGED_HELD" }
:local carrierMount [/container/mounts/find where list=<<VERIFY:CARRIER_LIST>> and dst="/data"]
:if (([:len $carrierMount] != 1) || ([:tostr $carrierMount] != <<VERIFY:CARRIER_MOUNT_ID>>)) do={ :error "SI9B_CARRIER_CHANGED_HELD" }
:if (([/container/mounts/get $carrierMount src] != <<VERIFY:CARRIER_SRC>>) || ([/container/mounts/get $carrierMount mode] != <<VERIFY:CARRIER_MODE>>)) do={ :error "SI9B_CARRIER_CHANGED_HELD" }
:local carrierSrc [:tostr [/container/mounts/get $carrierMount src]]
:if ([:pick $carrierSrc 0 1] = "/") do={ :set carrierSrc [:pick $carrierSrc 1 [:len $carrierSrc]] }
:if ($carrierSrc != "nvme1/test/data") do={ :error "SI9B_CARRIER_CHANGED_HELD" }
:local issuedRun [/file/find where (name="nvme1/test/data/si9b-52a28134" or name="/nvme1/test/data/si9b-52a28134")]
:if ([:len $issuedRun] > 1) do={ :error "SI9B_RUN_DIR_NOT_UNIQUE_HELD" }
:if (([:len $issuedRun] = 1) && ([:tostr $issuedRun] != <<VERIFY:RUN_DIR_ID>>)) do={ :error "SI9B_RUN_DIR_CHANGED_HELD" }
:local t [/file/find where (name="nvme1/trader-vps-si9b-52a28134-arm64.tar" or name="/nvme1/trader-vps-si9b-52a28134-arm64.tar")]
:if ([:len $t] > 1) do={ :error "SI9B_TAR_NOT_UNIQUE" }
:if ([:len $t] = 1) do={ :if ([/file/get $t size] != 168735744) do={ :error "SI9B_FOREIGN_TAR" }; /file/remove $t }
:for wait from=1 to=12 do={ :if ([:len [/file/find where (name="nvme1/trader-vps-si9b-52a28134-arm64.tar" or name="/nvme1/trader-vps-si9b-52a28134-arm64.tar")]] != 0) do={ :delay 5s } }
:if ([:len [/file/find where (name="nvme1/trader-vps-si9b-52a28134-arm64.tar" or name="/nvme1/trader-vps-si9b-52a28134-arm64.tar")]] != 0) do={ :error "SI9B_TAR_STILL_PRESENT_HELD" }
:put "SI9B_TAR_ABSENT run 52a28134"
:local R "nvme1/test/data/si9b-52a28134"
:local Rq ("/" . $R . "/")
:local first "none"
:for pass from=1 to=2 do={
  :local refs 0
  :local carrier [/container/find where name="trader-test"]
  :if (([:len $carrier] != 1) || ([:tostr $carrier] != <<VERIFY:CARRIER_CONTAINER_ID>>)) do={ :error "SI9B_CARRIER_CHANGED_HELD" }
  :if (([/container/get $carrier root-dir] != <<VERIFY:CARRIER_ROOT>>) || ([/container/get $carrier mountlists] != <<VERIFY:CARRIER_LISTS>>) || ([<<VERIFY:CARRIER_IMAGE_GET:$carrier>>] != <<VERIFY:CARRIER_IMAGE>>)) do={ :error "SI9B_CARRIER_CHANGED_HELD" }
  :local carrierMount [/container/mounts/find where list=<<VERIFY:CARRIER_LIST>> and dst="/data"]
  :if (([:len $carrierMount] != 1) || ([:tostr $carrierMount] != <<VERIFY:CARRIER_MOUNT_ID>>)) do={ :error "SI9B_CARRIER_CHANGED_HELD" }
  :if (([/container/mounts/get $carrierMount src] != <<VERIFY:CARRIER_SRC>>) || ([/container/mounts/get $carrierMount mode] != <<VERIFY:CARRIER_MODE>>)) do={ :error "SI9B_CARRIER_CHANGED_HELD" }
  :local carrierSrc [:tostr [/container/mounts/get $carrierMount src]]
  :if ([:pick $carrierSrc 0 1] = "/") do={ :set carrierSrc [:pick $carrierSrc 1 [:len $carrierSrc]] }
  :if ($carrierSrc != "nvme1/test/data") do={ :error "SI9B_CARRIER_CHANGED_HELD" }
  :local issuedRun [/file/find where (name="nvme1/test/data/si9b-52a28134" or name="/nvme1/test/data/si9b-52a28134")]
  :if ([:len $issuedRun] > 1) do={ :error "SI9B_RUN_DIR_NOT_UNIQUE_HELD" }
  :if (([:len $issuedRun] = 1) && ([:tostr $issuedRun] != <<VERIFY:RUN_DIR_ID>>)) do={ :error "SI9B_RUN_DIR_CHANGED_HELD" }
  :local carrierRefs 0
  :foreach c in=[/container/find] do={
    { :local p [:tostr [/container/get $c root-dir]]; :if ([:pick $p 0 1] = "/") do={ :set p [:pick $p 1 [:len $p]] }; :local q ("/" . $p . "/"); :if (([:typeof [:find $q "//" -1]] != "nil") || ([:typeof [:find $q "/./" -1]] != "nil") || ([:typeof [:find $q "/../" -1]] != "nil") || ([:pick $q 0 [:len $Rq]] = $Rq) || ([:pick $Rq 0 [:len $q]] = $q)) do={ :set refs ($refs + 1); :put ("SI9B-RUNDIR-REF root-dir " . [/container/get $c name]) } }
    { :local p [:tostr [/container/get $c layer-dir]]; :if ([:pick $p 0 1] = "/") do={ :set p [:pick $p 1 [:len $p]] }; :local q ("/" . $p . "/"); :if (([:typeof [:find $q "//" -1]] != "nil") || ([:typeof [:find $q "/./" -1]] != "nil") || ([:typeof [:find $q "/../" -1]] != "nil") || ([:pick $q 0 [:len $Rq]] = $Rq) || ([:pick $Rq 0 [:len $q]] = $q)) do={ :set refs ($refs + 1); :put ("SI9B-RUNDIR-REF layer-dir " . [/container/get $c name]) } }
  }
  :foreach m in=[/container/mounts/find] do={
    :if ([:tostr $m] = [:tostr $carrierMount]) do={ :set carrierRefs ($carrierRefs + 1); :put "SI9B-RUNDIR-CARRIER original trader-test /data" } else={
      { :local p [:tostr [/container/mounts/get $m src]]; :if ([:pick $p 0 1] = "/") do={ :set p [:pick $p 1 [:len $p]] }; :local q ("/" . $p . "/"); :if (([:typeof [:find $q "//" -1]] != "nil") || ([:typeof [:find $q "/./" -1]] != "nil") || ([:typeof [:find $q "/../" -1]] != "nil") || ([:pick $q 0 [:len $Rq]] = $Rq) || ([:pick $Rq 0 [:len $q]] = $q)) do={ :set refs ($refs + 1); :put ("SI9B-RUNDIR-REF mount " . [/container/mounts/get $m list] . " " . [/container/mounts/get $m dst]) } }
    }
  }
  { :local p [:tostr [/container/config/get layer-dir]]; :if ([:pick $p 0 1] = "/") do={ :set p [:pick $p 1 [:len $p]] }; :local q ("/" . $p . "/"); :if (([:typeof [:find $q "//" -1]] != "nil") || ([:typeof [:find $q "/./" -1]] != "nil") || ([:typeof [:find $q "/../" -1]] != "nil") || ([:pick $q 0 [:len $Rq]] = $Rq) || ([:pick $Rq 0 [:len $q]] = $q)) do={ :set refs ($refs + 1); :put ("SI9B-RUNDIR-REF config layer-dir") } }
  { :local p [:tostr [/container/config/get tmpdir]]; :if ([:pick $p 0 1] = "/") do={ :set p [:pick $p 1 [:len $p]] }; :local q ("/" . $p . "/"); :if (([:typeof [:find $q "//" -1]] != "nil") || ([:typeof [:find $q "/./" -1]] != "nil") || ([:typeof [:find $q "/../" -1]] != "nil") || ([:pick $q 0 [:len $Rq]] = $Rq) || ([:pick $Rq 0 [:len $q]] = $q)) do={ :set refs ($refs + 1); :put ("SI9B-RUNDIR-REF config tmpdir") } }
  :local own ""
  :local foreign 0
  :foreach f in=[/file/find where name~"^/?nvme1/test/data/si9b-52a28134/[^/]+\$"] do={
    :local n [:tostr [/file/get $f name]]
    :if ([:pick $n 0 1] = "/") do={ :set n [:pick $n 1 [:len $n]] }
    :local k [:pick $n ([:len $R] + 1) [:len $n]]
    :local hit false
    :if ([:pick $n 0 ([:len $R] + 1)] = ($R . "/")) do={ :foreach o in={"ws";"wsx";"sbox";"probe";"layers"} do={ :if ($k = $o) do={ :set hit true } } }
    :if ($hit) do={ :set own ($own . " " . $k) } else={ :set foreign ($foreign + 1); :put ("SI9B-RUNDIR-FOREIGN " . $n) }
  }
  :local d [/file/find where (name=$R or name=("/" . $R))]
  :if ([:len $d] > 1) do={ :error "SI9B_RUN_DIR_NOT_UNIQUE_HELD" }
  :local sig "absent"
  :if ([:len $d] = 1) do={ :if ([/file/get $d type] != <<VERIFY:DIR_TYPE>>) do={ :error "SI9B_RUN_DIR_NOT_DIRECTORY_HELD" }; :set sig ([:tostr $d] . $own) }
  :put ("SI9B-RUNDIR-CENSUS pass " . $pass . " containers " . [:len [/container/find]] . " mounts " . [:len [/container/mounts/find]] . " refs " . $refs . " foreign " . $foreign . " entries" . $own)
  :if ($carrierRefs != 1) do={ :error "SI9B_CARRIER_CHANGED_HELD" }
  :if ($refs != 0) do={ :error "SI9B_RUN_DIR_REFERENCED_HELD" }
  :if ($foreign != 0) do={ :error "SI9B_RUN_DIR_FOREIGN_ENTRY_HELD" }
  :if ($pass = 1) do={ :set first $sig } else={
    :if ($sig != $first) do={ :error "SI9B_RUN_DIR_CHANGED_HELD" }
    :if ([:len $d] = 1) do={ /file/remove $d }
  }
}
:for wait from=1 to=12 do={ :if ([:len [/file/find where (name=$R or name=("/" . $R))]] != 0) do={ :delay 5s } }
:if ([:len [/file/find where (name=$R or name=("/" . $R))]] != 0) do={ :error "SI9B_RUN_DIR_STILL_PRESENT_HELD" }
:put "SI9B_FILES_REMOVED run 52a28134: the RouterOS tar copy and the run directory are absent; the data-side layout is removed only by Root native si9b-retire"
}
