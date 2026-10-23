# LX-09 /proc/1/environ keeps the original block after sh unsets the variables

- Plan line(s): .cache/linux-design/PLAN.md :730
- Plan text: :730 "/proc/1/environ keeps the original block after sh unsets the variables."
- Question: After a shell unsets an environment variable, does /proc/<pid>/environ still show it?
- Answer: Yes. The file shows the environment set at execve; later changes (putenv, environ edits) are not reflected. Reading it needs a PTRACE_MODE_READ_FSCREDS check (root, or same uid with ptrace rights).
- Sources (official; accessed 2026-10-23):
  - https://man7.org/linux/man-pages/man5/proc_pid_environ.5.html
    Quote: "this file will not reflect those changes."
- Date: 2026-10-23
- Verdict: VERIFIED
- What it changes in the plan: An entrypoint that only unsets a secret leaves it readable in its own /proc/<pid>/environ. The entrypoint must exec the long-running program with a clean environment (exec replaces the block), and a container check asserts that no TRADER_VAULT_KEY* name appears in /proc/1/environ (under LX AMENDMENT 6 this applies to the trader-sbox entrypoint).
