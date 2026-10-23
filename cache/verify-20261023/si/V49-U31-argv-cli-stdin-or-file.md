# V49: argv CLIs taking the prompt from stdin or a file

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 3405, 791
- Unverified item: U31
- Access date: 2026-10-23

## Question
Does each pinned argv CLI (agy, grok, copilot, kimi) accept its prompt from stdin or a file?

## Answer
Current docs: Grok Build has --prompt-file and does not read piped stdin into the prompt; Copilot documents -p in argv only (piped stdin only with --fleet); Kimi Code documents -p in argv only; for agy no official reference was found (third-party pages only). The pinned versions decide.

## Sources (official, accessed 2026-10-23)
- https://github.com/xai-org/grok-build/blob/main/crates/codegen/xai-grok-pager/docs/user-guide/14-headless-mode.md : "Headless mode does not read piped stdin into the prompt. ... Prompt from a file."
- https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference : "Execute a prompt programmatically (exits after completion)."

## Verdict
NOT WEB-VERIFIABLE (needs the SI19 --help capture and probe on the pinned versions)

## What it changes in the plan
No correction. deciders.toml can move grok to --prompt-file if the pinned version has it; copilot and kimi likely stay argv with PROMPT_TOO_LARGE.
