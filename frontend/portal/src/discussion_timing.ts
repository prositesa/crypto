import { equal, integer, nullable, object, oneOf, PayloadRefused, text } from "./json";
import type { Json } from "./json";

// Original supplier 9ea45edcbdaf3385ccaf8f9fca8a32fe8ea2bef2, brain_records.py
// ClockSampleV1/ClockEstimateV1/ExchangeObservationV1/ExchangeTimingV1,
// OriginalDeadlineV1/FinalDecisionOrigin; clock.py and clock_service.py constructors.
// These are detached historical DATA. No browser clock measurement or policy is applied.
const SHA = /^[0-9a-f]{64}$/;
const REASONS = ["NO_SAMPLE", "INVALIDATED", "SAMPLES_STALE", "CLOCK_STEPPED", "OFFSET_ALARM", "OFFSET_UNRESOLVED", "UNCERTAINTY_TOO_LARGE", "OFFSET_NEAR_ALARM", "UNCERTAINTY_ELEVATED", "RESYNC_OVERDUE", "SERVER_TIME_INVALID", "RTT_NEGATIVE"] as const;
export function discussionField(value: Json | undefined, pattern: RegExp): string {
  const result = text(value);
  if (pattern.exec(result)?.[0] !== result) throw new PayloadRefused();
  return result;
}
export interface DiscussionClockSample {
  readonly offset_ns: bigint; readonly rtt_ns: bigint; readonly uncertainty_ns: bigint;
  readonly anchor_utc_ns: bigint; readonly anchor_mono_ns: bigint; readonly server_time_ms: bigint;
}
export interface DiscussionClockEstimate {
  readonly state: "OK" | "DEGRADED" | "NO_TRADE"; readonly reasons: readonly string[];
  readonly offset_ns: bigint | null; readonly uncertainty_ns: bigint | null;
  readonly rtt_ns: bigint | null; readonly sample_age_ns: bigint | null;
  readonly samples_usable: bigint; readonly samples_held: bigint;
}
export interface DiscussionExchangeObservation {
  readonly source: "BINANCE" | "BYBIT" | "OKX" | "KRAKEN";
  readonly host_utc_ns: bigint; readonly monotonic_ns: bigint;
  readonly selected_sample: DiscussionClockSample | null; readonly estimate: DiscussionClockEstimate;
}
export interface DiscussionTiming {
  readonly observation: DiscussionExchangeObservation | null; readonly exchange_ms: bigint | null;
  readonly unavailable_reason: "SOURCE_UNAVAILABLE" | "OFFSET_UNAVAILABLE" | null;
}
export interface DiscussionDeadline {
  readonly deadline_utc_ns: bigint; readonly deadline_exch_ms: bigint; readonly origin: DiscussionTiming;
}
export interface DiscussionFinalOrigin {
  readonly book: "PAPER"; readonly settings_generation: bigint;
  readonly settings_record_hash: string; readonly settings_sha256: string;
}
export interface DiscussionOpening {
  readonly source_record_hash: string; readonly at_utc_ns: bigint;
  readonly opened: DiscussionTiming; readonly deadline: DiscussionDeadline;
  readonly started_record_hash: string; readonly candidate_record_hash: string;
  readonly final_origin: DiscussionFinalOrigin | null;
}
function nativeInteger(value: Json | undefined): bigint {
  if (typeof value === "bigint") return value;
  if (typeof value !== "number" || !Number.isSafeInteger(value)) throw new PayloadRefused();
  return BigInt(value);
}
function nonnegative(value: Json | undefined): bigint {
  const n = nativeInteger(value); if (n < 0n) throw new PayloadRefused(); return n;
}
function sample(value: Json | undefined): DiscussionClockSample {
  const o = object(value, ["offset_ns", "rtt_ns", "uncertainty_ns", "anchor_utc_ns", "anchor_mono_ns", "server_time_ms"]);
  const server = nativeInteger(o.server_time_ms); if (server <= 0n) throw new PayloadRefused();
  return { offset_ns: nativeInteger(o.offset_ns), rtt_ns: nonnegative(o.rtt_ns), uncertainty_ns: nonnegative(o.uncertainty_ns), anchor_utc_ns: nativeInteger(o.anchor_utc_ns), anchor_mono_ns: nonnegative(o.anchor_mono_ns), server_time_ms: server };
}
function estimate(value: Json | undefined): DiscussionClockEstimate {
  const o = object(value, ["state", "reasons", "offset_ns", "uncertainty_ns", "rtt_ns", "sample_age_ns", "samples_usable", "samples_held"]);
  if (!Array.isArray(o.reasons)) throw new PayloadRefused();
  return {
    state: oneOf(o.state, ["OK", "DEGRADED", "NO_TRADE"] as const), reasons: o.reasons.map(v => oneOf(v, REASONS)),
    offset_ns: nullable(o.offset_ns, nativeInteger), uncertainty_ns: nullable(o.uncertainty_ns, nonnegative),
    rtt_ns: nullable(o.rtt_ns, nonnegative), sample_age_ns: nullable(o.sample_age_ns, nonnegative),
    samples_usable: nonnegative(o.samples_usable), samples_held: nonnegative(o.samples_held),
  };
}
function observation(value: Json | undefined): DiscussionExchangeObservation {
  const o = object(value, ["source", "host_utc_ns", "monotonic_ns", "selected_sample", "estimate"]);
  return { source: oneOf(o.source, ["BINANCE", "BYBIT", "OKX", "KRAKEN"] as const), host_utc_ns: nativeInteger(o.host_utc_ns), monotonic_ns: nativeInteger(o.monotonic_ns), selected_sample: nullable(o.selected_sample, sample), estimate: estimate(o.estimate) };
}
export function discussionTiming(value: Json | undefined): DiscussionTiming {
  const o = object(value, ["observation", "exchange_ms", "unavailable_reason"]);
  const observed = nullable(o.observation, observation), exchange = nullable(o.exchange_ms, integer);
  const reason = nullable(o.unavailable_reason, v => oneOf(v, ["SOURCE_UNAVAILABLE", "OFFSET_UNAVAILABLE"] as const));
  if (observed === null) {
    if (exchange !== null || reason !== "SOURCE_UNAVAILABLE") throw new PayloadRefused();
  } else {
    const e = observed.estimate;
    // Original OffsetEstimate.usable_for_signing checks captured fields, not state==OK.
    if (e.offset_ns === null || e.uncertainty_ns === null || e.reasons.includes("UNCERTAINTY_TOO_LARGE")) {
      if (exchange !== null || reason !== "OFFSET_UNAVAILABLE") throw new PayloadRefused();
    } else {
      const original = observed.host_utc_ns + e.offset_ns;
      const corrected = original / 1_000_000n - (original < 0n && original % 1_000_000n !== 0n ? 1n : 0n);
      if (exchange !== corrected || reason !== null) throw new PayloadRefused();
    }
  }
  return { observation: observed, exchange_ms: exchange, unavailable_reason: reason };
}
function deadline(value: Json | undefined): DiscussionDeadline {
  const o = object(value, ["deadline_utc_ns", "deadline_exch_ms", "origin"]), origin = discussionTiming(o.origin);
  if (origin.exchange_ms === null) throw new PayloadRefused();
  return { deadline_utc_ns: integer(o.deadline_utc_ns), deadline_exch_ms: integer(o.deadline_exch_ms), origin };
}
/** None is omitted by the original DTO serializer; an actual origin remains PAPER DATA. */
export function discussionFinalOrigin(value: Json | undefined): DiscussionFinalOrigin | null {
  if (value === undefined) return null;
  const o = object(value, ["book", "settings_generation", "settings_record_hash", "settings_sha256"]);
  equal(o.book, "PAPER");
  const generation = integer(o.settings_generation), record = discussionField(o.settings_record_hash, SHA);
  if (generation === 0n || record === "0".repeat(64)) throw new PayloadRefused();
  return { book: "PAPER", settings_generation: generation, settings_record_hash: record, settings_sha256: discussionField(o.settings_sha256, SHA) };
}
export function sameDiscussionOrigin(a: DiscussionFinalOrigin | null, b: DiscussionFinalOrigin | null): boolean {
  return a === null || b === null ? a === b : a.book === b.book && a.settings_generation === b.settings_generation && a.settings_record_hash === b.settings_record_hash && a.settings_sha256 === b.settings_sha256;
}
export function discussionOpening(value: Json | undefined): DiscussionOpening {
  const o = object(value, ["source_record_hash", "at_utc_ns", "opened", "deadline", "started_record_hash", "candidate_record_hash"], ["final_origin"]);
  return { source_record_hash: discussionField(o.source_record_hash, SHA), at_utc_ns: integer(o.at_utc_ns), opened: discussionTiming(o.opened), deadline: deadline(o.deadline), started_record_hash: discussionField(o.started_record_hash, SHA), candidate_record_hash: discussionField(o.candidate_record_hash, SHA), final_origin: discussionFinalOrigin(o.final_origin) };
}
