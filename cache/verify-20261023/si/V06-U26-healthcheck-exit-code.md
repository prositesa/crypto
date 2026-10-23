# V06: healthcheck by exit code; status shows probe output

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 314, 3399
- Unverified item: U26
- Access date: 2026-10-23

## Question
Does RouterOS judge container health by the exit code alone and show the probe output?

## Answer
Yes. The RouterOS 7.25 container manual says healthchecks rely on exit codes (0 healthy, non-zero unhealthy) and that healthcheck-status shows the status plus the probe output. The doc's example shows a 'Healthy' status; the other strings remain for FN33's /console/inspect.

## Sources (official, accessed 2026-10-23)
- https://manual.mikrotik.com/docs/7.25/containers/ : "Healthchecks rely on standard exit codes. ... displays the current status of the application within the container as well as the output from the probe"

## Verdict
VERIFIED

## What it changes in the plan
None. Confirms the trader-sbox-health design of line 314.
