{
# SI9 ROUTE B TEST ONLY, run 52a28134, U2. HUMAN execution only after the Root ACK of the final rendered kit; import verbose=yes.
# Q13: at most one trader-si9b container runs at a time; all four must be stopped before this file starts one.
:foreach n in={"trader-si9b-ws";"trader-si9b-wsx";"trader-si9b-sbox";"trader-si9b-probe"} do={ :local o [/container/find where name=$n]; :if ([:len $o] != 1) do={ :error ("SI9B_NOT_UNIQUE " . $n) }; :if (!(<<VERIFY:V_STOPPED:$o>>)) do={ :error ("SI9B_ONE_AT_A_TIME_REFUSED " . $n) } }
:local c [/container/find where name="trader-si9b-probe"]
:if ([:len $c] != 1) do={ :error "SI9B_NOT_UNIQUE probe" }
:foreach L in={"si9b-ws";"si9b-ws3";"si9b-wsxpos";"si9b-v2a";"si9b-v2b";"si9b-v2c";"si9b-v2d";"si9b-fresh";"si9b-sbun";"si9b-sbrw";"si9b-sb"} do={
  :if (!(<<VERIFY:V_STOPPED:$c>>)) do={ :error ("SI9B_NOT_STOPPED probe " . $L) }
  /container/set $c mountlists=$L
  :log info ("SI9B-MARK 52a28134 U2 " . $L)
  /container/start $c
  :delay 40s
  :put ("SI9B-HCSHOW " . $L . " " . [<<VERIFY:V_HC_SHOW:$c>>])
  {
    :local st false
    :for i from=1 to=30 do={ :if ($st = false) do={ :delay 5s; :if (<<VERIFY:V_STOPPED:$c>>) do={ :set st true } } }
    :if ($st = false) do={ :error "SI9B_STOP_TIMEOUT probe" }
  }
}
:put "SI9B_U2_DONE: now run LOGPRINT and send the whole transcript"
}
