{
# SI9 ROUTE B TEST ONLY, run 52a28134, U5. HUMAN execution only after the Root ACK of the final rendered kit; import verbose=yes.
# Q13: at most one trader-si9b container runs at a time; all four must be stopped before this file starts one.
:foreach n in={"trader-si9b-ws";"trader-si9b-wsx";"trader-si9b-sbox";"trader-si9b-probe"} do={ :local o [/container/find where name=$n]; :if ([:len $o] != 1) do={ :error ("SI9B_NOT_UNIQUE " . $n) }; :if (!(<<VERIFY:V_STOPPED:$o>>)) do={ :error ("SI9B_ONE_AT_A_TIME_REFUSED " . $n) } }
:local c [/container/find where name="trader-si9b-wsx"]
:if ([:len $c] != 1) do={ :error "SI9B_NOT_UNIQUE trader-si9b-wsx" }
:if (!(<<VERIFY:V_STOPPED:$c>>)) do={ :error "SI9B_NOT_STOPPED trader-si9b-wsx" }
/container/set $c mountlists=si9b-wsxpos envlists=si9b-ws
{
  :local n0 [:len [/log/find where message~"WORKSHOP_BENCH_EXPORTED"]]
  :log info "SI9B-MARK 52a28134 U5 wsx-baseline"
  /container/start $c
  :local ok false
  :for i from=1 to=24 do={ :if ($ok = false) do={ :delay 5s; :if ([:len [/log/find where message~"WORKSHOP_BENCH_EXPORTED"]] > $n0) do={ :set ok true } } }
  :if ($ok = false) do={ :error "SI9B_READY_TIMEOUT U5 wsx-baseline" }
}
{
  :log info "SI9B-MARK 52a28134 stop wsx"
  /container/stop $c
  {
    :local st false
    :for i from=1 to=12 do={ :if ($st = false) do={ :delay 5s; :if (<<VERIFY:V_STOPPED:$c>>) do={ :set st true } } }
    :if ($st = false) do={ :error "SI9B_STOP_TIMEOUT wsx" }
  }
}
/container/set $c mountlists=si9b-v2a envlists=si9b-wsk
{
  :local n0 [:len [/log/find where message~"WORKSHOP_VAULT_KEY_REFUSED"]]
  :log info "SI9B-MARK 52a28134 U5 wsx-placeholder"
  /container/start $c
  :local ok false
  :for i from=1 to=24 do={ :if ($ok = false) do={ :delay 5s; :if ([:len [/log/find where message~"WORKSHOP_VAULT_KEY_REFUSED"]] > $n0) do={ :set ok true } } }
  :if ($ok = false) do={ :error "SI9B_READY_TIMEOUT U5 wsx-placeholder" }
}
{
  :local st false
  :for i from=1 to=12 do={ :if ($st = false) do={ :delay 5s; :if (<<VERIFY:V_STOPPED:$c>>) do={ :set st true } } }
  :if ($st = false) do={ :error "SI9B_STOP_TIMEOUT wsx-placeholder" }
}
/container/set $c envlists=si9b-ws
{
  :local n0 [:len [/log/find where message~"WORKSHOP_UNRESTORED_MOUNT"]]
  :log info "SI9B-MARK 52a28134 U5 v2a"
  /container/start $c
  :local ok false
  :for i from=1 to=24 do={ :if ($ok = false) do={ :delay 5s; :if ([:len [/log/find where message~"WORKSHOP_UNRESTORED_MOUNT"]] > $n0) do={ :set ok true } } }
  :if ($ok = false) do={ :error "SI9B_READY_TIMEOUT U5 v2a" }
}
{
  :local st false
  :for i from=1 to=12 do={ :if ($st = false) do={ :delay 5s; :if (<<VERIFY:V_STOPPED:$c>>) do={ :set st true } } }
  :if ($st = false) do={ :error "SI9B_STOP_TIMEOUT v2a" }
}
/container/set $c mountlists=si9b-v2b
{
  :local n0 [:len [/log/find where message~"WORKSHOP_UNRESTORED_MOUNT"]]
  :log info "SI9B-MARK 52a28134 U5 v2b"
  /container/start $c
  :local ok false
  :for i from=1 to=24 do={ :if ($ok = false) do={ :delay 5s; :if ([:len [/log/find where message~"WORKSHOP_UNRESTORED_MOUNT"]] > $n0) do={ :set ok true } } }
  :if ($ok = false) do={ :error "SI9B_READY_TIMEOUT U5 v2b" }
}
{
  :local st false
  :for i from=1 to=12 do={ :if ($st = false) do={ :delay 5s; :if (<<VERIFY:V_STOPPED:$c>>) do={ :set st true } } }
  :if ($st = false) do={ :error "SI9B_STOP_TIMEOUT v2b" }
}
/container/set $c mountlists=si9b-v2c
{
  :local n0 [:len [/log/find where message~"WORKSHOP_UNRESTORED_MOUNT"]]
  :log info "SI9B-MARK 52a28134 U5 v2c"
  /container/start $c
  :local ok false
  :for i from=1 to=24 do={ :if ($ok = false) do={ :delay 5s; :if ([:len [/log/find where message~"WORKSHOP_UNRESTORED_MOUNT"]] > $n0) do={ :set ok true } } }
  :if ($ok = false) do={ :error "SI9B_READY_TIMEOUT U5 v2c" }
}
{
  :local st false
  :for i from=1 to=12 do={ :if ($st = false) do={ :delay 5s; :if (<<VERIFY:V_STOPPED:$c>>) do={ :set st true } } }
  :if ($st = false) do={ :error "SI9B_STOP_TIMEOUT v2c" }
}
/container/set $c mountlists=si9b-v2d
{
  :local n0 [:len [/log/find where message~"WORKSHOP_UNRESTORED_MOUNT"]]
  :log info "SI9B-MARK 52a28134 U5 v2d"
  /container/start $c
  :local ok false
  :for i from=1 to=24 do={ :if ($ok = false) do={ :delay 5s; :if ([:len [/log/find where message~"WORKSHOP_UNRESTORED_MOUNT"]] > $n0) do={ :set ok true } } }
  :if ($ok = false) do={ :error "SI9B_READY_TIMEOUT U5 v2d" }
}
{
  :local st false
  :for i from=1 to=12 do={ :if ($st = false) do={ :delay 5s; :if (<<VERIFY:V_STOPPED:$c>>) do={ :set st true } } }
  :if ($st = false) do={ :error "SI9B_STOP_TIMEOUT v2d" }
}
/container/set $c mountlists=si9b-fresh
{
  :local n0 [:len [/log/find where message~"WORKSHOP_BENCH_HELD_EXPORT_TRANSPORT_REFUSED"]]
  :log info "SI9B-MARK 52a28134 U5 fresh"
  /container/start $c
  :local ok false
  :for i from=1 to=24 do={ :if ($ok = false) do={ :delay 5s; :if ([:len [/log/find where message~"WORKSHOP_BENCH_HELD_EXPORT_TRANSPORT_REFUSED"]] > $n0) do={ :set ok true } } }
  :if ($ok = false) do={ :error "SI9B_READY_TIMEOUT U5 fresh" }
}
{
  :local st false
  :for i from=1 to=12 do={ :if ($st = false) do={ :delay 5s; :if (<<VERIFY:V_STOPPED:$c>>) do={ :set st true } } }
  :if ($st = false) do={ :error "SI9B_STOP_TIMEOUT fresh" }
}
:local s [/container/find where name="trader-si9b-sbox"]
:if ([:len $s] != 1) do={ :error "SI9B_NOT_UNIQUE trader-si9b-sbox" }
:if (!(<<VERIFY:V_STOPPED:$s>>)) do={ :error "SI9B_NOT_STOPPED trader-si9b-sbox" }
/container/set $s mountlists=si9b-sbun
{
  :local n0 [:len [/log/find where message~"SBOX_UNRESTORED_MOUNT"]]
  :log info "SI9B-MARK 52a28134 U5 sbun"
  /container/start $s
  :local ok false
  :for i from=1 to=24 do={ :if ($ok = false) do={ :delay 5s; :if ([:len [/log/find where message~"SBOX_UNRESTORED_MOUNT"]] > $n0) do={ :set ok true } } }
  :if ($ok = false) do={ :error "SI9B_READY_TIMEOUT U5 sbun" }
}
:delay 60s
:if (<<VERIFY:V_STOPPED:$s>>) do={ :error "SI9B_SBUN_NOT_RUNNING" }
{
  :log info "SI9B-MARK 52a28134 stop sbun"
  /container/stop $s
  {
    :local st false
    :for i from=1 to=12 do={ :if ($st = false) do={ :delay 5s; :if (<<VERIFY:V_STOPPED:$s>>) do={ :set st true } } }
    :if ($st = false) do={ :error "SI9B_STOP_TIMEOUT sbun" }
  }
}
:put "SI9B_U5_DONE: run LOGPRINT and send"
}
