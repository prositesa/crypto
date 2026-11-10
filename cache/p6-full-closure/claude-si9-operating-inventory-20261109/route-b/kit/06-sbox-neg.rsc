{
# SI9 ROUTE B TEST ONLY, run 52a28134, U6. HUMAN execution only after the Root ACK of the final rendered kit; import verbose=yes.
# Q13: at most one trader-si9b container runs at a time; all four must be stopped before this file starts one.
:foreach n in={"trader-si9b-ws";"trader-si9b-wsx";"trader-si9b-sbox";"trader-si9b-probe"} do={ :local o [/container/find where name=$n]; :if ([:len $o] != 1) do={ :error ("SI9B_NOT_UNIQUE " . $n) }; :if (!(<<VERIFY:V_STOPPED:$o>>)) do={ :error ("SI9B_ONE_AT_A_TIME_REFUSED " . $n) } }
:local c [/container/find where name="trader-si9b-sbox"]
:if ([:len $c] != 1) do={ :error "SI9B_NOT_UNIQUE trader-si9b-sbox" }
:if (!(<<VERIFY:V_STOPPED:$c>>)) do={ :error "SI9B_NOT_STOPPED trader-si9b-sbox" }
/container/set $c mountlists=si9b-sbrw
:log info "SI9B-MARK 52a28134 U6 sbrw"
/container/start $c
:put "SI9B_SBOX_STARTED sbrw: open the shell now (shell lines U6)"
}
