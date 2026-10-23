# V07: healthcheck-cmd and /container/shell PID namespace and uid

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 3399, 2169
- Unverified item: U26
- Access date: 2026-10-23

## Question
Do healthcheck-cmd and /container/shell processes run as root inside the container's PID namespace?

## Answer
The RouterOS 7.25 container manual and CLI reference say nothing about the PID namespace or uid of healthcheck or shell processes.

## Sources (official, accessed 2026-10-23)
- https://manual.mikrotik.com/docs/7.25/containers/ : "(no relevant text)"

## Verdict
NOT WEB-VERIFIABLE (needs the SI9 acceptance check (readlink /proc/self/ns/pid against /proc/1/ns/pid) and SI10)

## What it changes in the plan
None.
