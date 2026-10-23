# V28: SO_PEERCRED across containers

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 3389
- Unverified item: U16
- Access date: 2026-10-23

## Question
SO_PEERCRED across containers through shared folders (identical uid maps).

## Answer
The kernel translates credentials passed over a Unix socket into the receiver's user namespace mappings, and unmapped ids become the overflow id 65534, which is exactly the PA-2 trigger. Whether the RouterOS maps are identical is a router fact.

## Sources (official, accessed 2026-10-23)
- https://man7.org/linux/man-pages/man7/user_namespaces.7.html : "translated into the corresponding values as per the receiving process's user and group ID mappings"

## Verdict
NOT WEB-VERIFIABLE (needs the brain P0 probe (BR-O1) before SI9 and SI14)

## What it changes in the plan
None; the PA-1/PA-2/PA-3 split matches the documented kernel behaviour.
