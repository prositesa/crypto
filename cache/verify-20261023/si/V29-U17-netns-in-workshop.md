# V29: network namespaces in the workshop

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 3390
- Unverified item: U17
- Access date: 2026-10-23

## Question
Can the workshop supervisor create network namespaces (CLONE_NEWNET with the container user namespace's CAP_SYS_ADMIN)?

## Answer
The kernel rule is documented: CLONE_NEWNET needs CAP_SYS_ADMIN, and non-user namespaces can be created with CAP_SYS_ADMIN in the caller's user namespace. Whether RouterOS's container seccomp or settings allow it is a router fact.

## Sources (official, accessed 2026-10-23)
- https://man7.org/linux/man-pages/man2/unshare.2.html : "Use of CLONE_NEWNET requires the CAP_SYS_ADMIN capability."
- https://man7.org/linux/man-pages/man7/user_namespaces.7.html : "the other types of namespaces can be created with just the CAP_SYS_ADMIN capability in the caller's user namespace"

## Verdict
NOT WEB-VERIFIABLE (needs SI14 check C-W9 on the router)

## What it changes in the plan
None.
