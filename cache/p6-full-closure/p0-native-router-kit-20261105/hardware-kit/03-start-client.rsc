{
# HUMAN: starts p0b ONLY after the actual p0a P0-LISTEN with the exact run and source.
# run 1093ee8bcde7e7589b734d2ae05bd37a; source c672ea3f4de80accaaeb23fee9ce77fba18aabddbcdd62e0ff2581d59e466143. The server has one 60 s total deadline.
:if ([:len [/log/find where message~"P0-LISTEN" and message~"1093ee8bcde7e7589b734d2ae05bd37a" and message~"c672ea3f4de80accaaeb23fee9ce77fba18aabddbcdd62e0ff2581d59e466143"]] = 0) do={ :error "NO_P0_LISTEN_YET" }
:local b [/container/find where name="p0b"]
:if ([:len $b] != 1) do={ :error "P0_CLIENT_NOT_UNIQUE" }
/container/start $b
:put "P0_CLIENT_STARTED run 1093ee8b"
}
