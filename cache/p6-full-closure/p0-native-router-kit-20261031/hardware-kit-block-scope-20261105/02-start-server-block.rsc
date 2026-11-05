{
# HUMAN: both image imports must have completed. Start server once.
:local a [/container/find where name="p0a"]
:if ([:len $a] != 1) do={ :error "P0_SERVER_NOT_UNIQUE" }
/container/start $a
# Read the actual P0-LISTEN line. Do not infer readiness from a delay.
/log/print where message~"P0-LISTEN"
}
