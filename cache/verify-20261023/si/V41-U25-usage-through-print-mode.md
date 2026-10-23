# V41: /usage through claude -p stream-json

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 3398, 1421
- Unverified item: U25
- Access date: 2026-10-23

## Question
Does /usage work through claude -p with stream-json?

## Answer
Documented: sending /usage as a prompt returns the report as an assistant message, with a structured usage_report (rows of kind session, weekly_all, weekly_scoped; percent 0-100; resets_at ISO 8601) when the session uses a claude.ai credential with a known plan type or user:profile scope. A `claude setup-token` token (CLAUDE_CODE_OAUTH_TOKEN) does not qualify by default; the text still arrives.

## Sources (official, accessed 2026-10-23)
- https://code.claude.com/docs/en/agent-sdk/typescript : "When you send /usage as a prompt, Claude Code delivers the report as an assistant message"

## Verdict
VERIFIED

## What it changes in the plan
No correction. The pre-flight of line 1421 must use a claude.ai sign-in (not a setup-token) to get usage_report, and fall back to the text otherwise.
