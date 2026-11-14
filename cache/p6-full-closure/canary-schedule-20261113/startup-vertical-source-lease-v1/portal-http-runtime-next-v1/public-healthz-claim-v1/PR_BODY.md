Draft: wire only public GET/HEAD /healthz to one fresh original Core HealthRequest/HealthReply exchange. Return an empty no-detail 200 only for RUNNING, otherwise 503, with the existing public watchdog and Host/method policy.

Stacked source dependency: #197 at 03f7e539; the new review goal is the explicitly claimed seven-file health consumer, not acceptance of inherited work. Full paired health requires its original redacted fact producer and remains open.

Implementation and validation are pending. Source/static checks, actual native roles/default service, integrated gates, review, verified merge and release remain required; Phase 6 is OPEN.
