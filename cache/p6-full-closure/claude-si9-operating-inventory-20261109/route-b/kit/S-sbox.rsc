{
# SI9 ROUTE B TEST ONLY, run 52a28134, stop helper S-sbox. HUMAN execution only after the Root ACK of the final rendered kit; import verbose=yes.
:local c [/container/find where name="trader-si9b-sbox"]
:if ([:len $c] != 1) do={ :error "SI9B_NOT_UNIQUE sbox" }
{
  :log info "SI9B-MARK 52a28134 stop sbox"
  /container/stop $c
  {
    :local st false
    :for i from=1 to=12 do={ :if ($st = false) do={ :delay 5s; :if (<<VERIFY:V_STOPPED:$c>>) do={ :set st true } } }
    :if ($st = false) do={ :error "SI9B_STOP_TIMEOUT sbox" }
  }
}
:put "SI9B_STOPPED sbox"
}
