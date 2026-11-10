{
# SI9 ROUTE B TEST ONLY, run 52a28134, U4. HUMAN execution only after the Root ACK of the final rendered kit; import verbose=yes.
# Q13: at most one trader-si9b container runs at a time; all four must be stopped before this file starts one.
:foreach n in={"trader-si9b-ws";"trader-si9b-wsx";"trader-si9b-sbox";"trader-si9b-probe"} do={ :local o [/container/find where name=$n]; :if ([:len $o] != 1) do={ :error ("SI9B_NOT_UNIQUE " . $n) }; :if (!(<<VERIFY:V_STOPPED:$o>>)) do={ :error ("SI9B_ONE_AT_A_TIME_REFUSED " . $n) } }
:local c [/container/find where name="trader-si9b-ws"]
:if ([:len $c] != 1) do={ :error "SI9B_NOT_UNIQUE trader-si9b-ws" }
:if (!(<<VERIFY:V_STOPPED:$c>>)) do={ :error "SI9B_NOT_STOPPED trader-si9b-ws" }
/container/set $c mountlists=si9b-ws
{
  :log info "SI9B-MARK 52a28134 U4 ws-restart"
  /container/start $c
  :local ok false
  :for i from=1 to=24 do={ :if ($ok = false) do={ :delay 5s; :if ([:len [/log/find where message="SI9B-MARK 52a28134 U4 ws-restart"]] != 1) do={ :error "SI9B_LOG_MARKER_LOST_OR_DUPLICATE U4 ws-restart" }; :local seen false; :foreach entry in=[/log/find] do={ :local msg [/log/get $entry message]; :if ($seen && ($msg ~ "WORKSHOP_BENCH_EXPORTED")) do={ :set ok true }; :if ($msg = "SI9B-MARK 52a28134 U4 ws-restart") do={ :set seen true } } } }
  :if ($ok = false) do={ :error "SI9B_READY_TIMEOUT U4 ws-restart" }
}
{
  :log info "SI9B-MARK 52a28134 stop ws"
  /container/stop $c
  {
    :local st false
    :for i from=1 to=12 do={ :if ($st = false) do={ :delay 5s; :if (<<VERIFY:V_STOPPED:$c>>) do={ :set st true } } }
    :if ($st = false) do={ :error "SI9B_STOP_TIMEOUT ws" }
  }
}
/container/set $c mountlists=si9b-ws3
{
  :log info "SI9B-MARK 52a28134 U4 ws3"
  /container/start $c
  :local ok false
  :for i from=1 to=24 do={ :if ($ok = false) do={ :delay 5s; :if ([:len [/log/find where message="SI9B-MARK 52a28134 U4 ws3"]] != 1) do={ :error "SI9B_LOG_MARKER_LOST_OR_DUPLICATE U4 ws3" }; :local seen false; :foreach entry in=[/log/find] do={ :local msg [/log/get $entry message]; :if ($seen && ($msg ~ "WORKSHOP_BENCH_FROZEN_KEY_MISSING")) do={ :set ok true }; :if ($msg = "SI9B-MARK 52a28134 U4 ws3") do={ :set seen true } } } }
  :if ($ok = false) do={ :error "SI9B_READY_TIMEOUT U4 ws3" }
}
{
  :local st false
  :for i from=1 to=12 do={ :if ($st = false) do={ :delay 5s; :if (<<VERIFY:V_STOPPED:$c>>) do={ :set st true } } }
  :if ($st = false) do={ :error "SI9B_STOP_TIMEOUT ws3" }
}
:put "SI9B_U4_DONE: run LOGPRINT and send"
}
