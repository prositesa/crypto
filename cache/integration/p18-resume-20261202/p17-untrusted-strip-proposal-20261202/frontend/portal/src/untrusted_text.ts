/** Display text only; identifiers and API coordinates retain their original source values.
 * Behavior reference: src/trader/obs/untrusted_text.py::strip_untrusted.
 * Python commit: ce50691ee28e0cd6ce3e836142dab0648f142156
 * Git blob: d390e8e925ebaf97eea726b4e97e78bb444fa246
 * SHA-256: c4cd933fbbd8dcd8c0620896be36f864dd50b98e0607394a055a7bc1df6e0caa
 * Only the original three removal classes apply. No HTML escaping, normalization,
 * transliteration or reordering. Astral and lone-surrogate text is preserved.
 * React escaping and the original API decoder remain separate unchanged boundaries.
 */
export type StripCounts = Readonly<{
  bidi: number;
  zero_width: number;
  control: number;
  total: number;
}>;

export type StripResult = Readonly<{
  text: string;
  counts: StripCounts;
}>;

export function strip_untrusted(text: string): StripResult {
  if (typeof text !== "string") throw new TypeError("text must be a native str");
  let bidi = 0;
  let zero_width = 0;
  let control = 0;
  const kept: string[] = [];
  // for...of iterates Unicode code points, retaining each original JS substring.
  // A lone surrogate is outside the removed ranges, just as in Python's str loop.
  for (const character of text) {
    const point = character.codePointAt(0)!;
    if (
      (point >= 0x202a && point <= 0x202e) ||
      (point >= 0x2066 && point <= 0x2069) ||
      point === 0x200e || point === 0x200f || point === 0x061c
    ) {
      bidi += 1;
    } else if (
      (point >= 0x200b && point <= 0x200d) || point === 0x2060 || point === 0xfeff
    ) {
      zero_width += 1;
    } else if (
      (point <= 0x1f && point !== 0x0a && point !== 0x09) ||
      (point >= 0x7f && point <= 0x9f)
    ) {
      control += 1;
    } else {
      kept.push(character);
    }
  }
  return { text: kept.join(""), counts: { bidi, zero_width, control, total: bidi + zero_width + control } };
}
