# synthetic stop script (a control, not the kit)
/container/stop [find where name="trader-workshop"]
:delay 15s
/container/stop [find where name="trader-brain"]
:delay 15s
/container stop [find where name=trader-vps]
:delay 15s
/container/stop [find where name="trader-sbox"]
