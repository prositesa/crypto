# LX-14 Whether env changes need a restart

- Plan line(s): .cache/linux-design/PLAN.md :733
- Plan text: :733 "whether env changes need a restart;"
- Question: Does a changed /container/envs value reach a running container?
- Answer: Not documented. The 7.24 CLI reference lists a read-only env-current next to the configurable env and envlists, which suggests the running environment can differ from the configured one until a restart.
- Sources (official; accessed 2026-10-23):
  - https://manual.mikrotik.com/docs/7.24/cli-reference/container/
    Quote: "env-current object"
- Date: 2026-10-23
- Verdict: NOT WEB-VERIFIABLE (needs a router test)
- What it changes in the plan: None; R4 already stops and starts after adding the key.
