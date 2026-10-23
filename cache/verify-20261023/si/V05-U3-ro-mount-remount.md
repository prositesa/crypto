# V05: container root remounting a mode=ro mount rw

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 341, 342, 3376 (C-SB14)
- Unverified item: U3
- Access date: 2026-10-23

## Question
Can a container's root remount a RouterOS mode=ro mount read-write?

## Answer
RouterOS 7.25 confirms the mode values rw, ro, rw,noexec, ro,noexec. The Linux man page says read-only and noexec flags become locked when a mount reaches a less privileged mount namespace, so if RouterOS creates the ro mount outside the container's user namespace, container root should get EPERM. That is kernel design, not a RouterOS statement.

## Sources (official, accessed 2026-10-23)
- https://manual.mikrotik.com/docs/7.25/cli-reference/container/mounts/ : "mode: enum (rw | ro | rw,noexec | ro,noexec)"
- https://man7.org/linux/man-pages/man7/mount_namespaces.7.html : "settings become locked when propagated from a more privileged to a less privileged mount namespace, and may not be changed"

## Verdict
NOT WEB-VERIFIABLE (needs C-SB14 on the router)

## What it changes in the plan
None. The plan's conservative 'ro is not a boundary' stays until C-SB14; the expected C-SB14 result is a refused remount.
