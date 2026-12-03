import { useEffect, useRef, useState } from "react";
import { PortalReadError } from "./api";
import type { PortalReadClient, ReadError } from "./api";
import type { SystemLiveSnapshot, SystemRiskSnapshot, SystemStatusKind, SystemStatusSnapshot } from "./system_status";
import type { Locale } from "./i18n";
import { dictionary } from "./i18n";
import type { TimedRead } from "./freshness";
import { strip_untrusted } from "./untrusted_text";

function Data({ value, trusted = false }: { value: string; trusted?: boolean }) {
  return <bdi dir="ltr">{trusted ? value : strip_untrusted(value).text}</bdi>;
}
function ReadTime({ ns, locale }: { ns: bigint; locale: Locale }) {
  const formatted = new Intl.DateTimeFormat(locale === "ar" ? "ar-SA-u-nu-latn-ca-gregory" : "en-GB", { timeZone: "UTC", dateStyle: "medium", timeStyle: "medium" }).format(new Date(Number(ns / 1_000_000n)));
  return <Data value={formatted} trusted />;
}
/** The actual rendered read facts; no field controls an action or a current-health badge. */
export function SystemStatusSnapshotView({ snapshot, locale, unavailable = false }: { snapshot: SystemStatusSnapshot; locale: Locale; unavailable?: boolean }) {
  const t = dictionary(locale), yesNo = (value: boolean) => value ? t.systemYes : t.systemNo;
  const rows = snapshot.kind === "live" ? [snapshot.flags] : snapshot.rows;
  return <>
    {unavailable && <p className="account-unknown">{t.systemSnapshotUnknown}</p>}
    <p className="muted">{t.systemCaptured} · {t.systemReadUtc}: <ReadTime ns={snapshot.asOfUtcNs} locale={locale} /></p>
    {snapshot.kind === "live" ? <dl className="learning-summary">
      <div><dt>{t.systemAuthorizationFlag}</dt><dd>{yesNo(snapshot.flags.live_authorized)}</dd></div>
      <div><dt>{t.systemStopFlag}</dt><dd>{yesNo(snapshot.flags.stop_live_this_process)}</dd></div>
      <div><dt>{t.systemEmergencyFlag}</dt><dd>{yesNo(snapshot.flags.emergency_this_process)}</dd></div>
    </dl> : <div className="table-scroll"><table><caption className="sr-only">{t.systemRiskTitle}</caption><thead><tr>{[t.systemScope, t.systemVenue, t.systemDurable, t.systemRiskState, t.systemDayLatch, t.systemTripCount].map(title => <th scope="col" key={title}>{title}</th>)}</tr></thead><tbody>{snapshot.rows.map(row => <tr key={`${row.scope}:${row.venue_id}`}>
      <th scope="row">{row.scope === "AGGREGATE" ? t.systemAggregate : t.systemVenue}</th><td>{row.venue_id === null ? t.systemNoVenue : <Data value={row.venue_id} />}</td><td>{yesNo(row.durable)}</td><td><Data value={row.status} /></td><td>{yesNo(row.day_latched)}</td><td><Data value={row.trip_count.toString()} trusted /></td>
    </tr>)}</tbody></table></div>}
    <details className="source-reference"><summary>{t.systemSourceDetails}</summary><dl className="learning-fields"><div><dt><bdi dir="ltr">request_id</bdi></dt><dd><Data value={snapshot.requestId} /></dd></div><div><dt><bdi dir="ltr">as_of_utc_ns</bdi></dt><dd><Data value={snapshot.asOfUtcNs.toString()} trusted /></dd></div></dl>
      {snapshot.kind === "risk" && <p className="muted">{t.systemObservationNote}</p>}
      <ol className="learning-values">{rows.map((row, i) => <li key={i}><dl className="learning-fields">{Object.entries(row).map(([key, value]) => <div key={key}><dt><bdi dir="ltr">{key}</bdi></dt><dd><Data value={String(value)} trusted={typeof value === "bigint" || typeof value === "boolean"} /></dd></div>)}</dl></li>)}</ol>
    </details>
  </>;
}

export function SystemStatusPanel({ client, locale, available }: { client: PortalReadClient; locale: Locale; available: boolean }) {
  const t = dictionary(locale);
  const [live, setLive] = useState<TimedRead<SystemLiveSnapshot> | null>(null), [risk, setRisk] = useState<TimedRead<SystemRiskSnapshot> | null>(null);
  const [loading, setLoading] = useState<SystemStatusKind | null>(null);
  const [errors, setErrors] = useState<Record<SystemStatusKind, ReadError | null>>({ live: null, risk: null });
  const generation = useRef(0), inflight = useRef<SystemStatusKind | null>(null);
  useEffect(() => () => { generation.current += 1; inflight.current = null; client.cancel(); }, [client]);
  useEffect(() => {
    if (!available) { generation.current += 1; inflight.current = null; client.cancel(); setLoading(null); }
  }, [available, client]);
  const read = async (kind: SystemStatusKind) => {
    if (!available || inflight.current !== null) return;
    const current = ++generation.current; inflight.current = kind; setLoading(kind); setErrors(previous => ({ ...previous, [kind]: null }));
    try {
      const result = await client.systemStatus(kind);
      if (generation.current !== current || !available || document.hidden || !navigator.onLine) return;
      if (result.value.kind === "live") setLive({ value: result.value, timing: result.timing });
      else setRisk({ value: result.value, timing: result.timing });
    } catch (error) {
      if (generation.current === current) setErrors(previous => ({ ...previous, [kind]: error instanceof PortalReadError ? error.code : "INVALID_RESPONSE" }));
    } finally {
      if (generation.current === current) { inflight.current = null; setLoading(null); }
    }
  };
  const cancel = () => {
    const kind = inflight.current;
    generation.current += 1; inflight.current = null; client.cancel(); setLoading(null);
    if (kind !== null) setErrors(previous => ({ ...previous, [kind]: "CANCELLED" }));
  };
  const errorText = (error: ReadError) => error === "AUTH_REQUIRED" ? t.auth : error === "INVALID_RESPONSE" ? t.invalid : error === "DEADLINE" ? t.deadline : error === "CANCELLED" ? t.cancelled : error === "LIMIT" ? t.systemLimit : error === "BAD_REQUEST" ? t.systemBadQuery : t.failed;
  return <section className="learning-panel" aria-label={t.systemStatusTitle}><p className="subtle-note">{t.systemSeparateReads}</p>
    {(["live", "risk"] as const).map(kind => {
      const snapshot = kind === "live" ? live : risk, error = errors[kind];
      return <section className="card" key={kind} aria-label={kind === "live" ? t.systemProcessTitle : t.systemRiskTitle}>
        <h2>{kind === "live" ? t.systemProcessTitle : t.systemRiskTitle}</h2><p className="muted">{kind === "live" ? t.systemProcessNote : t.systemRiskNote}</p>
        <div className="table-controls"><button onClick={() => { void read(kind); }} disabled={!available || loading !== null}>{kind === "live" ? t.systemReadLive : t.systemReadRisk}</button>{loading === kind && <button onClick={cancel}>{t.systemCancel}</button>}</div>
        <p role="status">{loading === kind ? t.loading : error !== null ? errorText(error) : snapshot === null ? t.systemNotRead : t.systemCaptured}</p>
        {snapshot !== null && <SystemStatusSnapshotView snapshot={snapshot.value} locale={locale} unavailable={!available || error !== null} />}
      </section>;
    })}
  </section>;
}
