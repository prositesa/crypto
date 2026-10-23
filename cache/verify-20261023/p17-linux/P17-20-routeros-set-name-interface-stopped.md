# P17-20 /container/set name= and interface= on a stopped container

- Plan line(s): .cache/p17-design/PLAN.md :1857
- Plan text: :1857 "/container/set name= and interface= on a stopped container;"
- Question: Can name and interface be changed with /container/set on a stopped container?
- Answer: Both are documented /container arguments in the 7.24 CLI reference (name string; interface mandatory); no page says whether set is refused while running or allowed while stopped.
- Sources (official; accessed 2026-10-23):
  - https://manual.mikrotik.com/docs/7.24/cli-reference/container/
    Quote: "name string privileged bool interface ( mandatory ) multi"
- Date: 2026-10-23
- Verdict: NOT WEB-VERIFIABLE (needs RS0 /console/inspect and the same-version dry run)
- What it changes in the plan: None.
