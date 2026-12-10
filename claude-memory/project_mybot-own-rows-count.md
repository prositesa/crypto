---
name: mybot-own-rows-count
description: "2026-12-09 user decision: mybot rows with no original code (class O, our own implementation) count as done when their own tests pass"
metadata:
  node_type: memory
  type: project
  originSessionId: 3e576a17-98d5-4fd5-b94e-ceea59dd4ff0
  modified: 2026-12-08T23:53:22.884Z
---

On 2026-12-09 the user chose option A: FEATURES rows with no original code (class O, about 40-44 rows, built by us from a design/description) are counted as done (✅) when our own tests pass on Linux x86 and an independent check re-ran them. They carry an "OWN" label in the row so it stays visible they are not original code.

**Why:** the user wanted the completion number to reflect work actually built and tested; the strict "originals only" standard had left about 40 working, tested features out of the count.

**How to apply:** keep the strict standard (blob-identical originals + original tests) for rows that HAVE an original; for class-O rows count ✅ only after an independent re-run of their tests, label them OWN, state limits (no router/live/real brains). Rows previously lowered for lacking an original (150, 196, B22, E7, E11) may be re-raised to ✅ OWN on the same basis. Rows needing router, live brains, keys or user decisions stay ◐. Supersedes the "class-O stays ◐" handling in [[mybot-original-depth]] for counting only; it does not allow replacing an existing original with a rewrite.
