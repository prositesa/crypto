{
# HUMAN, ONCE: both image imports must have completed (S). The run is one-shot.
:local a [/container/find where name="p0a"]
:if ([:len $a] != 1) do={ :error "P0_SERVER_NOT_UNIQUE" }
:if ([:len [/log/find where message~"P0-LISTEN" and message~"1093ee8bcde7e7589b734d2ae05bd37a"]] != 0) do={ :error "P0_RUN_ALREADY_STARTED_DO_NOT_REPEAT" }
:if ([:len [/file/find where name="nvme1/test/data/p0-1093ee8b/1093ee8bcde7e7589b734d2ae05bd37a"]] != 0) do={ :error "P0_RUN_ALREADY_STARTED_DO_NOT_REPEAT" }
/container/start $a
:put "P0_SERVER_STARTED run 1093ee8b: now run 03-start-client.rsc (repeat it only while it says NO_P0_LISTEN_YET)"
}
