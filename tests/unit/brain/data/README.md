# Golden output schemas of the brain (task B2)

These three files are the canonical JSON bytes (`trader_domain.canonical_json`: sorted keys, ASCII,
no white space) of the portable output schemas that `trader_domain.brain_outputs.PORTABLE_SCHEMAS`
hands to the AI command-line tools. They are SYNTHETIC: written by the B2 engineer from the code on
2026-10-15. The field sets follow the quant drafts in `.cache/brain-design/quant-ml/*.schema.json`
(git-ignored; tests never read that path), with the bounds of brain plan task B2 and the
conditional-plan fields of its AMENDMENT 1.

| file | schema id |
|---|---|
| `brain.forecast.v1.schema.json` | FORECASTER and SCREENER: one row per symbol of the evidence pack |
| `brain.advisor.v1.schema.json` | BULL, BEAR, RISK and PORTFOLIO: one candidate symbol |
| `brain.decision.v1.schema.json` | FINAL: the decision for one symbol, as a conditional plan |

`tests/unit/brain/test_outputs.py` compares the bytes of each file and their SHA-256 with what the
code produces. A change of a schema is deliberate: rewrite the file and the pinned digest in the
same change, and append rather than rename (task B9 appends the critique fields to the advisor).

The canary schema of task B6 is kept apart, because the canary is a probe and not a role answer
(it is not an `OutputSchemaId`): `brain.canary.v1.schema.json` holds the canonical bytes of
`trader_domain.brain_canary.CANARY_SCHEMA` (`{"ok": true, "echo": "<nonce>"}`, closed), written
from the code on 2026-10-29 (P78-3), and `tests/unit/brain/test_outputs_canary.py` pins its bytes
and SHA-256 the same way.

`account_entry_matrix.json` carries the Claude and agy account-metadata cases from task B6
(AMENDMENT 6, P78-2 design T3). The IMAGE helper test reads the expected helper decisions.
`tests/unit/brain/test_account_matrix.py` retains Gemini's real filesystem checks.
