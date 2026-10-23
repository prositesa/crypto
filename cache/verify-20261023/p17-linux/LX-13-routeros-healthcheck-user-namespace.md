# LX-13 healthcheck-cmd user and namespace

- Plan line(s): .cache/linux-design/PLAN.md :733
- Plan text: :733 "healthcheck-cmd user and namespace;"
- Question: As which user, and in which namespaces, does RouterOS run healthcheck-cmd?
- Answer: Not documented. The manual's example probes curl -f https://localhost:8123, which suggests the command runs inside the container's network namespace; the user is not stated.
- Sources (official; accessed 2026-10-23):
  - https://manual.mikrotik.com/docs/7.24/containers/
    Quote: "healthcheck-cmd="curl -f https://localhost:8123""
- Date: 2026-10-23
- Verdict: NOT WEB-VERIFIABLE (needs a canary healthcheck that prints id and its namespaces)
- What it changes in the plan: None.
