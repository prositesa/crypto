# synthetic start script (a control, not the kit)
:local waited 0
:while ([:len [/disk find where slot="nvme1"]] = 0 && $waited < 180) do={
    :delay 1s
    :set waited ($waited + 1)
}
/container/start [find where name="trader-sbox"]
:delay 60s
/container/start [find where name="trader-vps"]
:delay 20s
/container start [find where name=trader-brain]
:delay 60s
/container/start [find where name="trader-workshop"]
