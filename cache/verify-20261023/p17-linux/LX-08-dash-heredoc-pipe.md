# LX-08 The dash here-doc is a pipe

- Plan line(s): .cache/linux-design/PLAN.md :729
- Plan text: :729 "The dash here-doc is a pipe: checked by container check C3."
- Question: Does dash (Debian 13) feed a here-document through a pipe rather than a temporary file?
- Answer: Yes. dash 0.5.12-12 (trixie) openhere() creates a pipe; a document up to PIPESIZE is written directly, a larger one by a forked child. No temporary file is involved.
- Sources (official; accessed 2026-10-23):
  - https://sources.debian.org/data/main/d/dash/0.5.12-12/src/redir.c
    Quote: "if (pipe(pip) < 0)"
- Date: 2026-10-23
- Verdict: VERIFIED
- What it changes in the plan: None; C3 keeps checking it in the built image (the base could change dash).
