/** Bounded strict JSON. Int64 source coordinates never pass through binary64. */
export type Json = null | boolean | string | number | bigint | Json[] | { [key: string]: Json };
export const MAX_FRAME_BYTES = 262_144;
// Parser allocation follows the native frame. Field readers keep their own smaller bounds.
// Learning command rationales/measurement names have no independent native text cap.
const MAX_JSON_STRING_CHARS = MAX_FRAME_BYTES;
export const INT64_MAX = 9_223_372_036_854_775_807n;

export class PayloadRefused extends Error {
  constructor() { super("PAYLOAD_REFUSED"); }
}

export type IntegerMode = "int64" | "recovery-native" | "discussion-native" | "status-native" | "promotion-native" | "paper-native";
export function parseJson(source: string, integerMode: IntegerMode = "int64"): Json {
  if (integerMode !== "int64" && integerMode !== "recovery-native" && integerMode !== "discussion-native" && integerMode !== "status-native" && integerMode !== "promotion-native" && integerMode !== "paper-native") throw new PayloadRefused();
  if (new TextEncoder().encode(source).length > MAX_FRAME_BYTES) throw new PayloadRefused();
  let at = 0;
  let nodes = 0;
  const refuse = (): never => { throw new PayloadRefused(); };
  const space = () => { while (/[\t\n\r ]/.test(source[at] ?? "x")) at += 1; };
  const quoted = (): string => {
    const begin = at++;
    let escaped = false;
    while (at < source.length) {
      const char = source[at++];
      if (!escaped && char === '"') {
        let result: unknown;
        try { result = JSON.parse(source.slice(begin, at)); } catch { return refuse(); }
        if (typeof result !== "string" || result.length > MAX_JSON_STRING_CHARS) return refuse();
        for (const part of result) {
          const code = part.codePointAt(0)!;
          if (code >= 0xd800 && code <= 0xdfff) return refuse();
        }
        return result;
      }
      if (!escaped && char === "\\") escaped = true;
      else escaped = false;
    }
    return refuse();
  };
  const value = (depth: number): Json => {
    if (++nodes > 50_000 || depth > 32) return refuse();
    space();
    const char = source[at];
    if (char === '"') return quoted();
    if (char === "{" || char === "[") {
      at += 1;
      const array = char === "[";
      const close = array ? "]" : "}";
      const result: Json[] | { [key: string]: Json } = array ? [] : Object.create(null);
      space();
      if (source[at] === close) { at += 1; return result; }
      while (at < source.length) {
        space();
        if (array) (result as Json[]).push(value(depth + 1));
        else {
          if (source[at] !== '"') return refuse();
          const key = quoted();
          if (Object.hasOwn(result, key)) return refuse();
          space();
          if (source[at++] !== ":") return refuse();
          (result as { [key: string]: Json })[key] = value(depth + 1);
        }
        space();
        const next = source[at++];
        if (next === close) return result;
        if (next !== ",") return refuse();
      }
      return refuse();
    }
    for (const [literal, result] of [["true", true], ["false", false], ["null", null]] as const) {
      if (source.startsWith(literal, at)) { at += literal.length; return result; }
    }
    const match = /^-?(?:0|[1-9][0-9]*)/.exec(source.slice(at));
    if (match === null || match[0] === "-0" || (integerMode === "int64" && match[0].length > 20)) return refuse();
    at += match[0].length;
    const integer = BigInt(match[0]);
    // Original recovery/clock/status/promotion/PAPER DATA has native unbounded integer fields. Only
    // their fixed routes opt in; outer refs still pass through integer().
    if (integerMode !== "int64") return integer;
    if (integer < -INT64_MAX - 1n || integer > INT64_MAX) return refuse();
    return integer >= BigInt(Number.MIN_SAFE_INTEGER) && integer <= BigInt(Number.MAX_SAFE_INTEGER)
      ? Number(integer) : integer;
  };
  const result = value(0);
  space();
  if (at !== source.length) return refuse();
  return result;
}

export type ObjectValue = { [key: string]: Json };
export function object(value: Json | undefined, required: readonly string[], optional: readonly string[] = []): ObjectValue {
  if (value === null || typeof value !== "object" || Array.isArray(value)) throw new PayloadRefused();
  if (required.some(key => !Object.hasOwn(value, key)) ||
      Object.keys(value).some(key => !required.includes(key) && !optional.includes(key))) throw new PayloadRefused();
  return value;
}
export function list(value: Json | undefined, maximum: number): Json[] {
  if (!Array.isArray(value) || value.length > maximum) throw new PayloadRefused();
  return value;
}
export function text(value: Json | undefined, maximum = 4096): string {
  if (typeof value !== "string" || value.length > maximum || value.includes("\0")) throw new PayloadRefused();
  return value;
}
export function oneOf<const T extends readonly string[]>(value: Json | undefined, choices: T): T[number] {
  const candidate = text(value);
  if (!choices.includes(candidate)) throw new PayloadRefused();
  return candidate as T[number];
}
export function integer(value: Json | undefined): bigint {
  if ((typeof value !== "bigint" && (typeof value !== "number" || !Number.isSafeInteger(value))) ||
      BigInt(value) < 0n || BigInt(value) > INT64_MAX) throw new PayloadRefused();
  return BigInt(value);
}
export function count(value: Json | undefined, maximum: number): number {
  const result = integer(value);
  if (result > BigInt(maximum)) throw new PayloadRefused();
  return Number(result);
}
export function flag(value: Json | undefined): boolean {
  if (typeof value !== "boolean") throw new PayloadRefused();
  return value;
}
export function decimal(value: Json | undefined): string {
  const result = text(value, 256);
  // Decimal values are display text; there is no financial arithmetic in the browser.
  if (!/^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?$/.test(result)) throw new PayloadRefused();
  return result;
}
export function nullable<T>(value: Json | undefined, read: (value: Json | undefined) => T): T | null {
  if (value === null) return null;
  return read(value);
}
export function equal(value: Json | undefined, expected: Json): void {
  if (value !== expected) throw new PayloadRefused();
}
export function matching(value: Json | undefined, pattern: RegExp): string {
  const result = text(value);
  if (!pattern.test(result)) throw new PayloadRefused();
  return result;
}

/** exchange_models._valid_symbol / health_wire.SymbolName; preserve the original spelling. */
export function exchangeSymbol(value: Json | undefined): string {
  const result = text(value);
  if ([...result].length === 0 || [...result].length > 64 || result !== result.toUpperCase() ||
      !/^[\p{L}\p{M}\p{N}\p{P}\p{S}]+$/u.test(result)) throw new PayloadRefused();
  return result;
}
