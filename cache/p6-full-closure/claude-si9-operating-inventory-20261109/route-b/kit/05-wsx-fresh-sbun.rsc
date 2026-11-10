{
# SI9 ROUTE B TEST ONLY, run 52a28134, U5. HUMAN execution only after the Root ACK of the final rendered kit; import verbose=yes.
# Q13: at most one trader-si9b container runs at a time; all four must be stopped before this file starts one.
:foreach n in={"trader-si9b-ws";"trader-si9b-wsx";"trader-si9b-sbox";"trader-si9b-probe"} do={ :local o [/container/find where name=$n]; :if ([:len $o] != 1) do={ :error ("SI9B_NOT_UNIQUE " . $n) }; :if (!(<<VERIFY:V_STOPPED:$o>>)) do={ :error ("SI9B_ONE_AT_A_TIME_REFUSED " . $n) } }
:local c [/container/find where name="trader-si9b-wsx"]
:if ([:len $c] != 1) do={ :error "SI9B_NOT_UNIQUE trader-si9b-wsx" }
:if (!(<<VERIFY:V_STOPPED:$c>>)) do={ :error "SI9B_NOT_STOPPED trader-si9b-wsx" }
/container/set $c mountlists=si9b-wsxpos envlists=si9b-ws
{
  :log info "SI9B-MARK 52a28134 U5 wsx-baseline"
  /container/start $c
  :local ok false
  :for i from=1 to=24 do={ :if ($ok = false) do={ :delay 5s; :if ([:len [/log/find where message="SI9B-MARK 52a28134 U5 wsx-baseline"]] != 1) do={ :error "SI9B_LOG_MARKER_LOST_OR_DUPLICATE U5 wsx-baseline" }; :local seen false; :foreach entry in=[/log/find] do={ :local msg [/log/get $entry message]; :if ($seen && ($msg ~ "WORKSHOP_BENCH_EXPORTED")) do={ :set ok true }; :if ($msg = "SI9B-MARK 52a28134 U5 wsx-baseline") do={ :set seen true } } } }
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
  :log info "SI9B-MARK 52a28134 U5 wsx-placeholder"
  /container/start $c
  :local ok false
  :for i from=1 to=24 do={ :if ($ok = false) do={ :delay 5s; :if ([:len [/log/find where message="SI9B-MARK 52a28134 U5 wsx-placeholder"]] != 1) do={ :error "SI9B_LOG_MARKER_LOST_OR_DUPLICATE U5 wsx-placeholder" }; :local seen false; :foreach entry in=[/log/find] do={ :local msg [/log/get $entry message]; :if ($seen && ($msg ~ "WORKSHOP_VAULT_KEY_REFUSED")) do={ :set ok true }; :if ($msg = "SI9B-MARK 52a28134 U5 wsx-placeholder") do={ :set seen true } } } }
  :if ($ok = false) do={ :error "SI9B_READY_TIMEOUT U5 wsx-placeholder" }
}
{
  :local st false
  :for i from=1 to=12 do={ :if ($st = false) do={ :delay 5s; :if (<<VERIFY:V_STOPPED:$c>>) do={ :set st true } } }
  :if ($st = false) do={ :error "SI9B_STOP_TIMEOUT wsx-placeholder" }
}
/container/set $c envlists=si9b-ws
{
  :log info "SI9B-MARK 52a28134 U5 v2a"
  /container/start $c
  :local ok false
  :for i from=1 to=24 do={ :if ($ok = false) do={ :delay 5s; :if ([:len [/log/find where message="SI9B-MARK 52a28134 U5 v2a"]] != 1) do={ :error "SI9B_LOG_MARKER_LOST_OR_DUPLICATE U5 v2a" }; :local seen false; :foreach entry in=[/log/find] do={ :local msg [/log/get $entry message]; :if ($seen && ($msg ~ "WORKSHOP_UNRESTORED_MOUNT")) do={ :set ok true }; :if ($msg = "SI9B-MARK 52a28134 U5 v2a") do={ :set seen true } } } }
  :if ($ok = false) do={ :error "SI9B_READY_TIMEOUT U5 v2a" }
}
{
  :local st false
  :for i from=1 to=12 do={ :if ($st = false) do={ :delay 5s; :if (<<VERIFY:V_STOPPED:$c>>) do={ :set st true } } }
  :if ($st = false) do={ :error "SI9B_STOP_TIMEOUT v2a" }
}
/container/set $c mountlists=si9b-v2b
{
  :log info "SI9B-MARK 52a28134 U5 v2b"
  /container/start $c
  :local ok false
  :for i from=1 to=24 do={ :if ($ok = false) do={ :delay 5s; :if ([:len [/log/find where message="SI9B-MARK 52a28134 U5 v2b"]] != 1) do={ :error "SI9B_LOG_MARKER_LOST_OR_DUPLICATE U5 v2b" }; :local seen false; :foreach entry in=[/log/find] do={ :local msg [/log/get $entry message]; :if ($seen && ($msg ~ "WORKSHOP_UNRESTORED_MOUNT")) do={ :set ok true }; :if ($msg = "SI9B-MARK 52a28134 U5 v2b") do={ :set seen true } } } }
  :if ($ok = false) do={ :error "SI9B_READY_TIMEOUT U5 v2b" }
}
{
  :local st false
  :for i from=1 to=12 do={ :if ($st = false) do={ :delay 5s; :if (<<VERIFY:V_STOPPED:$c>>) do={ :set st true } } }
  :if ($st = false) do={ :error "SI9B_STOP_TIMEOUT v2b" }
}
/container/set $c mountlists=si9b-v2c
{
  :log info "SI9B-MARK 52a28134 U5 v2c"
  /container/start $c
  :local ok false
  :for i from=1 to=24 do={ :if ($ok = false) do={ :delay 5s; :if ([:len [/log/find where message="SI9B-MARK 52a28134 U5 v2c"]] != 1) do={ :error "SI9B_LOG_MARKER_LOST_OR_DUPLICATE U5 v2c" }; :local seen false; :foreach entry in=[/log/find] do={ :local msg [/log/get $entry message]; :if ($seen && ($msg ~ "WORKSHOP_UNRESTORED_MOUNT")) do={ :set ok true }; :if ($msg = "SI9B-MARK 52a28134 U5 v2c") do={ :set seen true } } } }
  :if ($ok = false) do={ :error "SI9B_READY_TIMEOUT U5 v2c" }
}
{
  :local st false
  :for i from=1 to=12 do={ :if ($st = false) do={ :delay 5s; :if (<<VERIFY:V_STOPPED:$c>>) do={ :set st true } } }
  :if ($st = false) do={ :error "SI9B_STOP_TIMEOUT v2c" }
}
/container/set $c mountlists=si9b-v2d
{
  :log info "SI9B-MARK 52a28134 U5 v2d"
  /container/start $c
  :local ok false
  :for i from=1 to=24 do={ :if ($ok = false) do={ :delay 5s; :if ([:len [/log/find where message="SI9B-MARK 52a28134 U5 v2d"]] != 1) do={ :error "SI9B_LOG_MARKER_LOST_OR_DUPLICATE U5 v2d" }; :local seen false; :foreach entry in=[/log/find] do={ :local msg [/log/get $entry message]; :if ($seen && ($msg ~ "WORKSHOP_UNRESTORED_MOUNT")) do={ :set ok true }; :if ($msg = "SI9B-MARK 52a28134 U5 v2d") do={ :set seen true } } } }
  :if ($ok = false) do={ :error "SI9B_READY_TIMEOUT U5 v2d" }
}
{
  :local st false
  :for i from=1 to=12 do={ :if ($st = false) do={ :delay 5s; :if (<<VERIFY:V_STOPPED:$c>>) do={ :set st true } } }
  :if ($st = false) do={ :error "SI9B_STOP_TIMEOUT v2d" }
}
/container/set $c mountlists=si9b-fresh
{
  :log info "SI9B-MARK 52a28134 U5 fresh"
  /container/start $c
  :local ok false
  :for i from=1 to=24 do={ :if ($ok = false) do={ :delay 5s; :if ([:len [/log/find where message="SI9B-MARK 52a28134 U5 fresh"]] != 1) do={ :error "SI9B_LOG_MARKER_LOST_OR_DUPLICATE U5 fresh" }; :local seen false; :foreach entry in=[/log/find] do={ :local msg [/log/get $entry message]; :if ($seen && ($msg ~ "WORKSHOP_BENCH_HELD_EXPORT_TRANSPORT_REFUSED")) do={ :set ok true }; :if ($msg = "SI9B-MARK 52a28134 U5 fresh") do={ :set seen true } } } }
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
  :log info "SI9B-MARK 52a28134 U5 sbun"
  /container/start $s
  :local ok false
  :for i from=1 to=24 do={ :if ($ok = false) do={ :delay 5s; :if ([:len [/log/find where message="SI9B-MARK 52a28134 U5 sbun"]] != 1) do={ :error "SI9B_LOG_MARKER_LOST_OR_DUPLICATE U5 sbun" }; :local seen false; :foreach entry in=[/log/find] do={ :local msg [/log/get $entry message]; :if ($seen && ($msg ~ "SBOX_UNRESTORED_MOUNT")) do={ :set ok true }; :if ($msg = "SI9B-MARK 52a28134 U5 sbun") do={ :set seen true } } } }
  :if ($ok = false) do={ :error "SI9B_READY_TIMEOUT U5 sbun" }
}
:delay 60s
:if (!(<<VERIFY:V_RUNNING:$s>>)) do={ :error "SI9B_SBUN_NOT_RUNNING" }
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
