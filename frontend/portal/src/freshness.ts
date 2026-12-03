import { PayloadRefused } from "./json";

/** Browser monotonic samples; these are never compared with server monotonic or UTC coordinates. */
export interface ReadTiming {
  readonly startedMonoMs: number;
  readonly receivedMonoMs: number;
}
export interface TimedRead<T> { readonly value: T; readonly timing: ReadTiming }
export type FreshnessStatus = "fresh" | "stale" | "unknown";
export const DISPLAY_STALE_MS = 3_000n;
/** Existing P17 display policy, still subject to the phase's recorded native measurement. */

export function readTiming(startedMonoMs: number, receivedMonoMs: number): ReadTiming {
  if (!Number.isFinite(startedMonoMs) || !Number.isFinite(receivedMonoMs) ||
      startedMonoMs < 0 || receivedMonoMs < startedMonoMs ||
      receivedMonoMs > Number.MAX_SAFE_INTEGER) throw new PayloadRefused();
  return { startedMonoMs, receivedMonoMs };
}

/** Bound the complete request/body/decode interval conservatively, including fractional ms. */
export function transportBoundMs(timing: ReadTiming): bigint {
  const checked = readTiming(timing.startedMonoMs, timing.receivedMonoMs);
  return BigInt(Math.ceil(checked.receivedMonoMs - checked.startedMonoMs));
}

export function displayAgeMs(
  sourceAgeMs: bigint | null,
  timing: ReadTiming | null,
  nowMonoMs: number,
  available: boolean,
): bigint | null {
  if (sourceAgeMs === null || sourceAgeMs < 0n || timing === null || !available ||
      !Number.isFinite(nowMonoMs) || nowMonoMs < timing.receivedMonoMs ||
      nowMonoMs > Number.MAX_SAFE_INTEGER) return null;
  try {
    // The server projection occurred somewhere inside this request interval. The
    // whole RTT is an upper bound; local elapsed starts at the actual decode receipt.
    return sourceAgeMs + transportBoundMs(timing) + BigInt(Math.ceil(nowMonoMs - timing.receivedMonoMs));
  } catch {
    return null;
  }
}

export function freshnessStatus(ageMs: bigint | null): FreshnessStatus {
  return ageMs === null ? "unknown" : ageMs >= DISPLAY_STALE_MS ? "stale" : "fresh";
}

/** A semantic expiry timer uses the existing threshold instead of waiting for the age-label tick. */
export function expiryDelayMs(ageMs: bigint | null): number | null {
  if (ageMs === null || ageMs >= DISPLAY_STALE_MS) return null;
  return Number(DISPLAY_STALE_MS - ageMs);
}
