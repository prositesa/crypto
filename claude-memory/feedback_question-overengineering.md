---
name: feedback_question-overengineering
description: "Before optimizing or extending a costly guard/rule, ask whether it protects a real risk; the user wants a lean \"legendary\" bot on a home router"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 85437152-55c0-479b-ac80-6607b16cd72c
  modified: 2026-11-20T01:31:54.636Z
---

Before making an expensive check faster, adding another guard, or running a costly process rule, first ask whether it protects
against a real risk (money, positions, durable data, secrets, real races, external data). If not, propose removing it, with a
measurement, to the user.

**Why:** On 2026-11-19 a whole week's budget half-burned on making in-process self-tamper fences cheaper and on fixes the
reviews rejected; the user saw the design was absurd before Claude did («ابيه اسطوري مو هبل ... وهو اساسا على راوتر منزلي»).
Decisions SIMPLIFY-SELF-TAMPER-FENCES-20261119, PRICE-MOVES-LIMIT-ORDERS-20261119 and LEGENDARY-HOME-ROUTER-20261120 in
docs/spec/readme-answers.md followed.

**How to apply:** When a failure class or a cost is dominated by one kind of check, measure its share (failing tests, CPU,
tokens) and challenge the check's premise before optimizing it. Proportionate protection; router performance is first-class.
Related: [[feedback_lean-agent-use]], [[feedback_errors-become-rules]].
