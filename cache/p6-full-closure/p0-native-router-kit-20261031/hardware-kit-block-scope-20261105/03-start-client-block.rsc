{
# HUMAN ONLY AFTER actual current p0a P0-LISTEN with the exact run/source below.
# run aab47684f6504a208dbec37e8c95d52d; source327ad53d98a7ddb7bdb6f2288e4b1e78c9576f3323ec34fd12309cf8b8141dc1
# Server has one60s total deadline. Do not run a stale/retried session.
:local b [/container/find where name="p0b"]
:if ([:len $b] != 1) do={ :error "P0_CLIENT_NOT_UNIQUE" }
/container/start $b
}
