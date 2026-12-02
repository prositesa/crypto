import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { strip_untrusted } from "../src/untrusted_text.ts";

// Node 26.5.1's built-in erasable-type support loads the actual TS module directly.
// The corpus is data only; its original-source pin is traceability, not a runtime fence.
const corpus = JSON.parse(readFileSync(new URL("./untrusted_text.corpus.json", import.meta.url), "utf8"));
for (const item of corpus.cases) {
  test(`original Python strip semantics: ${item.id}`, () => {
    assert.deepEqual(strip_untrusted(item.input), item.expected);
  });
}

test("stripping is idempotent and the second pass removes no code points", () => {
  for (const item of corpus.cases) {
    const once = strip_untrusted(item.input);
    assert.deepEqual(strip_untrusted(once.text), {
      text: item.expected.text,
      counts: { bidi: 0, zero_width: 0, control: 0, total: 0 },
    });
  }
});

test("non-string input is refused with the original fixed error", () => {
  for (const value of [null, undefined, 42, true, {}, []]) {
    assert.throws(() => strip_untrusted(value), {
      name: "TypeError",
      message: "text must be a native str",
    });
  }
});
