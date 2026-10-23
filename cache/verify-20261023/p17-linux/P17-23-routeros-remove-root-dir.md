# P17-23 Whether /container/remove deletes the root-dir

- Plan line(s): .cache/p17-design/PLAN.md :1861; .cache/linux-design/PLAN.md :733 ("whether /container/remove deletes root-dir only")
- Plan text: P17 :1861 "whether /container/remove deletes the root-dir;"
- Question: When a container is removed, does RouterOS delete its root-dir folder (and only that)?
- Answer: Not documented. The current (7.26) manual's save and re-import example (the save command is not in the 7.24 manual) removes a container and re-adds it from a saved archive that carries the root-dir content, but it never states what remove does to the folder.
- Sources (official; accessed 2026-10-23):
  - https://manual.mikrotik.com/docs/containers/
    Quote: "This example shows how to save a container with root-dir content, remove it, and re-add it"
- Date: 2026-10-23
- Verdict: NOT WEB-VERIFIABLE (needs a dry run with a throwaway container on 7.24.5)
- What it changes in the plan: None. Keep a new root-dir per image version and delete old folders explicitly; never rely on remove for either outcome.
