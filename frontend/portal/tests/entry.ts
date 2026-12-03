export { parseJson, PayloadRefused, exchangeSymbol, text } from "../src/json";
export { decodeDiscussions, decodeMarketPage, decodeMarketDetail, latestDiscussion } from "../src/protocol";
export { advance, decodeFrame, emptyStream, PortalStream } from "../src/stream";
export { PortalReadClient } from "../src/api";
export { readTiming, transportBoundMs, displayAgeMs, freshnessStatus, expiryDelayMs } from "../src/freshness";
export { accountQuery, accountQueryHash, accountPath, decodeAccount, accountObservationAgeMs } from "../src/account";
export { learningQuery, learningPath, decodeLearning } from "../src/learning";
export { recoveryHistoryAppend, recoveryHistoryPrevious, recoveryQuery, recoveryPath, decodeRecovery } from "../src/recovery";
export { promotionHistoryAppend, promotionQuery, promotionPath, promotionCursorToken, promotionPinnedQuery, decodePromotion, PromotionRequestLimitError } from "../src/promotion";
export { systemStatusPath, decodeSystemStatus } from "../src/system_status";
export { libraryQuery, libraryFilters, libraryFreshQuery, libraryHistoryQuery, libraryReferenceQuery, libraryPath, libraryCursorToken, decodeLibrary, LibraryRequestLimitError } from "../src/library";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server.browser";
import { LearningSourceValue } from "../src/LearningPanel";
import { RecoveryNavigation, RecoverySourceValue } from "../src/RecoveryPanel";
import type { RecoveryHistory, RecoveryPage } from "../src/recovery";
import { DecisionList, BrainDesk } from "../src/App";
import { SystemStatusSnapshotView, SystemStatusPanel } from "../src/SystemStatusPanel";
import { LibrarySnapshotView, LibraryPanel } from "../src/LibraryPanel";
import { PromotionNavigation, PromotionSnapshotView, PromotionPanel } from "../src/PromotionPanel";
import type { PromotionHistory, PromotionPage } from "../src/promotion";
import type { TimedRead } from "../src/freshness";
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
export function promotionMarkup(page: PromotionPage, locale: Locale = "en", unavailable = false): string {
  return renderToStaticMarkup(createElement(PromotionSnapshotView, { page, locale, unavailable }));
}
export function promotionPanelMarkup(client: PortalReadClient, locale: Locale = "en", available = true): string {
  return renderToStaticMarkup(createElement(PromotionPanel, { client, locale, available }));
}
export function promotionNavigationMarkup(history: PromotionHistory<TimedRead<PromotionPage>>, locale: Locale = "en", available = true): string {
  return renderToStaticMarkup(createElement(PromotionNavigation, { history, locale, available, loading: false, previous: () => {}, next: () => {} }));
}
export function recoveryNavigationMarkup(history: RecoveryHistory<TimedRead<RecoveryPage>>, locale: Locale = "en", available = true): string {
  return renderToStaticMarkup(createElement(RecoveryNavigation, { history, locale, available, loading: false, previous: () => {}, next: () => {} }));
}

export { decodePaperAccountPayload } from "../src/paper_account";
export { paperPageQuery, paperScope, paperAccountPath, paperCutSha256, decodePaperAccount } from "../src/paper_account_transport";
export { PaperAccountController, paperAccountDirty, paperHistoryAppend } from "../src/paper_account_live";
import { PaperAccountPanel } from "../src/PaperAccountPanel";
import type { PaperAccountFrame } from "../src/paper_account";
import type { PaperHistory } from "../src/paper_account_live";
export function paperAccountMarkup(frame: PaperAccountFrame, history: PaperHistory, unavailable = false): string {
  return renderToStaticMarkup(createElement(PaperAccountPanel, { frame, history, locale: "en", status: unavailable ? "disconnected" : "ready" }));
}
