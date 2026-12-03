export { parseJson, PayloadRefused, exchangeSymbol, text } from "../src/json";
export { decodeDiscussions, decodeMarketPage, decodeMarketDetail, latestDiscussion } from "../src/protocol";
export { advance, decodeFrame, emptyStream, PortalStream } from "../src/stream";
export { PortalReadClient } from "../src/api";
export { readTiming, transportBoundMs, displayAgeMs, freshnessStatus, expiryDelayMs } from "../src/freshness";
export { accountQuery, accountQueryHash, accountPath, decodeAccount, accountObservationAgeMs } from "../src/account";
export { learningQuery, learningPath, decodeLearning } from "../src/learning";
export { recoveryQuery, recoveryPath, decodeRecovery } from "../src/recovery";
export { systemStatusPath, decodeSystemStatus } from "../src/system_status";
export { libraryQuery, libraryFilters, libraryFreshQuery, libraryHistoryQuery, libraryReferenceQuery, libraryPath, libraryCursorToken, decodeLibrary, LibraryRequestLimitError } from "../src/library";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server.browser";
import { LearningSourceValue } from "../src/LearningPanel";
import { RecoverySourceValue } from "../src/RecoveryPanel";
import { DecisionList, BrainDesk } from "../src/App";
import { SystemStatusSnapshotView, SystemStatusPanel } from "../src/SystemStatusPanel";
import { LibrarySnapshotView, LibraryPanel } from "../src/LibraryPanel";
import type { LibraryPage } from "../src/library";
import type { SystemStatusSnapshot } from "../src/system_status";
import type { PortalReadClient } from "../src/api";
import type { DiscussionPage } from "../src/protocol";
import type { Locale } from "../src/i18n";
import type { Json } from "../src/json";
/** Test-only rendering of the actual metadata component; production remains static browser assets. */
export function learningSourceMarkup(value: Json): string {
  return renderToStaticMarkup(createElement(LearningSourceValue, { value, locale: "ar" }));
}
export function recoverySourceMarkup(value: Json): string {
  return renderToStaticMarkup(createElement(RecoverySourceValue, { value, locale: "ar" }));
}
export function discussionMarkup(value: DiscussionPage, locale: Locale = "en", desk = false): string {
  return renderToStaticMarkup(createElement(desk ? BrainDesk : DecisionList, { state: { status: "ready", value, error: null, timing: null }, locale }));
}
export function systemStatusMarkup(snapshot: SystemStatusSnapshot, locale: Locale = "en", unavailable = false): string {
  return renderToStaticMarkup(createElement(SystemStatusSnapshotView, { snapshot, locale, unavailable }));
}
export function systemStatusPanelMarkup(client: PortalReadClient, locale: Locale = "en", available = true): string {
  return renderToStaticMarkup(createElement(SystemStatusPanel, { client, locale, available }));
}
export function libraryMarkup(page: LibraryPage, locale: Locale = "en", unavailable = false): string {
  return renderToStaticMarkup(createElement(LibrarySnapshotView, { page, locale, unavailable }));
}
export function libraryPanelMarkup(client: PortalReadClient, locale: Locale = "en", available = true): string {
  return renderToStaticMarkup(createElement(LibraryPanel, { client, locale, available }));
}
