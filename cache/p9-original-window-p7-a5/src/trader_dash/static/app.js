"use strict";

(() => {
  const PROVIDERS = Object.freeze({
    codex_cli: "Codex",
    claude_cli: "Claude",
    agy_cli: "Gemini · agy",
    grok_cli: "Grok",
    copilot_cli: "GitHub Copilot",
    kimi_cli: "Kimi",
  });
  const PAIR_ROUTE = "/api/v1/devices/pair";
  const BRAINS_ROUTE = "/api/v1/brains/";
  const CLAUDE = "claude_cli";
  const CLAUDE_ROUTE = BRAINS_ROUTE + CLAUDE;
  const CLAUDE_PROJECTION = "private-portal/v2";
  const SIGNIN_FRAME_PREFIX = "event: signin\ndata: ";
  const SHA256 = /^[a-f0-9]{64}$/;
  const ACCOUNT_ID = /^acc_[0-9A-HJKMNP-TV-Z]{26}$/;
  const SIGNIN_ID = /^sgn_[0-9A-HJKMNP-TV-Z]{26}$/;
  const PASTE_CODE = /^[\x21-\x7e]{8,2048}$/;
  const CLAUDE_HOSTS = new Set(["claude.ai", "claude.com"]);
  const CLAUDE_PLANS = new Set(["CLAUDE_FREE", "CLAUDE_PRO", "CLAUDE_MAX", "CLAUDE_TEAM", "CLAUDE_ENTERPRISE"]);
  const SWITCH_REASONS = new Set(["BLOCKED", "SIGNED_OUT", "PLAN_CHANGE", "REPLACED", "OTHER"]);
  const CLAUDE_DISPLAY_LABELS = Object.freeze({
    CONNECTED: "متصل",
    AUTH_REQUIRED: "يلزم تسجيل الدخول",
    UNAVAILABLE: "غير متاح",
    RATE_LIMITED: "الحصة منتهية",
    ERROR: "خطأ مؤقت",
  });
  const SIGNIN_FINAL = new Set(["DONE_OK", "FAILED", "EXPIRED", "CANCELLED"]);
  const SIGNIN_LABELS = Object.freeze({
    STARTING: "بدأ طلب الدخول. بانتظار تعليمات Claude.",
    WAITING_USER: "أكمل الدخول في صفحة Claude الرسمية.",
    CODE_SUBMITTED: "أُرسل الرمز. بانتظار نتيجة التحقق.",
    VERIFYING: "التحقق جارٍ.",
    DONE_OK: "اكتمل تسجيل الدخول. اعرض حالة الحساب للتحقق من الجاهزية.",
    FAILED: "تعذّر تسجيل الدخول.",
    EXPIRED: "انتهت صلاحية جلسة الدخول.",
    CANCELLED: "أُلغيت جلسة الدخول.",
  });
  const ACCOUNT_ACTIONS = Object.freeze({
    activate: ["تفعيل الحساب", "قد يؤجل Core تفعيل الحساب بسبب عمل جارٍ أو قيود الحصة. يظهر وقت النفاذ المسجّل بعد قبول الطلب."],
    signout: ["تسجيل الخروج", "سيُرسل طلب تسجيل الخروج من الحساب المحدد."],
    remove: ["إزالة الحساب", "سيُرسل طلب إزالة الحساب المحدد."],
    enable: ["تمكين Claude", "سيُرسل طلب تمكين Claude."],
    test: ["اختبار اتصال حساب Claude المفعّل", "سيختبر Core الحساب المفعّل وقت التنفيذ، بغض النظر عن الحساب المعروض. قد يستخدم الاختبار جزءًا من الحصة أو تترتب عليه رسوم."],
  });
  const CSRF = /^[A-Za-z0-9_-]{43}$/;
  const FRAME_BYTES = 256 * 1024;
  const SSE_FRAME_BYTES = FRAME_BYTES + 64;
  const PAGE_ROWS = 128;
  const state = {
    provider: "codex_cli", account: "", view: null, csrf: null,
    busy: false, controller: null, disableTarget: null, book: null,
    accountTarget: null, signin: null, signinStream: null, signinExpiry: null, signinDisplayRevision: 0,
  };
  const byId = (id) => document.getElementById(id);
  const elements = Object.fromEntries([
    "provider-select", "account-select", "provider-search", "provider-grid", "refresh",
    "notice", "account-count", "account-count-note", "active-account", "view-time",
    "models", "account-list", "account-page", "signin-state", "next-page", "disable-open",
    "discussion-refresh", "discussion-source", "discussion-list",
    "book-form", "book-refresh", "book-choice", "book-state", "book-save",
    "write-help", "device-state", "pair-form", "pair-code", "pair-submit", "disable-dialog",
    "disable-form", "disable-provider", "disable-confirm", "disable-cancel", "disable-submit",
    "claude-controls", "claude-plan", "claude-add-form", "claude-add", "claude-enable", "claude-test",
    "claude-action-dialog", "claude-action-title", "claude-action-detail", "claude-action-form",
    "claude-action-close", "claude-quota-warning", "claude-quota-reset", "claude-quota-terms",
    "claude-reason-field", "claude-reason",
    "claude-signin-dialog", "claude-signin-status", "claude-signin-expiry", "claude-signin-link",
    "claude-signin-url", "claude-signin-copy", "claude-signin-copy-status",
    "claude-signin-device", "claude-signin-code-form", "claude-signin-code", "claude-signin-send",
    "claude-signin-refresh", "claude-signin-cancel", "claude-signin-close",
  ].map((id) => [id, byId(id)]));

  class RequestRefused extends Error {
    constructor(status = 0) {
      super("PORTAL_REQUEST_UNCONFIRMED");
      this.status = status;
    }
  }
  class PageRevisionChanged extends RequestRefused {}
  class ClaudeUnavailable extends RequestRefused {}

  function sha256(value) {
    return typeof value === "string" && SHA256.test(value);
  }

  function accountId(value) {
    return typeof value === "string" && ACCOUNT_ID.test(value);
  }

  function signinId(value) {
    return typeof value === "string" && SIGNIN_ID.test(value);
  }

  function text(value) {
    return typeof value === "string" ? value : "غير معلوم";
  }

  function node(tag, content, className = "") {
    const element = document.createElement(tag);
    element.textContent = content;
    if (className) element.className = className;
    return element;
  }

  function notice(message, warning = false) {
    elements.notice.textContent = message;
    elements.notice.classList.toggle("warning", warning);
  }

  function controls() {
    const busy = state.busy;
    elements["discussion-refresh"].disabled = busy;
    elements["book-refresh"].disabled = busy;
    elements["book-choice"].disabled = busy || !state.book || !state.csrf;
    elements["book-save"].disabled = elements["book-choice"].disabled;
    elements["provider-grid"].setAttribute("aria-busy", String(busy));
    for (const id of ["provider-select", "refresh", "pair-submit", "pair-code", "disable-submit"]) {
      elements[id].disabled = busy;
    }
    for (const tile of elements["provider-grid"].querySelectorAll("button")) tile.disabled = busy;
    elements["account-select"].disabled = busy || !state.view;
    elements["next-page"].disabled = busy || !state.view?.nextAfter || Boolean(state.account);
    elements["disable-open"].disabled = busy || !state.view || !state.csrf;
    const claude = state.provider === CLAUDE && Boolean(state.view);
    const claudeWritable = claude && Boolean(state.csrf) && !busy;
    elements["claude-controls"].hidden = !claude;
    for (const id of ["claude-plan", "claude-add", "claude-enable", "claude-test"]) {
      elements[id].disabled = !claudeWritable;
    }
    for (const button of elements["account-list"].querySelectorAll("button")) {
      button.disabled = !claudeWritable;
    }
    elements["claude-signin-refresh"].disabled = busy || !state.signin
      || Boolean(state.signinStream && !state.signin.challengeFence);
    elements["claude-signin-cancel"].disabled = !claudeWritable || !state.signin || state.signin.final;
    elements["claude-signin-send"].disabled = !claudeWritable || elements["claude-signin-code-form"].hidden;
    elements["claude-signin-code"].disabled = elements["claude-signin-send"].disabled;
    elements["claude-signin-close"].disabled = busy;
    elements["write-help"].textContent = state.csrf
      ? (claude ? "تتطلب إجراءات Claude تأكيدك وتستخدم بيانات الجهاز المقترن."
        : "طلب التعطيل يتطلب تأكيدك ويستخدم العرض المقروء حاليًا.")
      : "القراءة متاحة للجهاز المقترن. لإجراء تغييرات، أقرنه في الصفحة الحالية.";
  }

  function clearPrivate() {
    clearDiscussions();
    state.book = null;
    elements["book-state"].textContent = "الإعداد الحالي غير مقروء.";
    elements["book-choice"].value = "";
    state.view = null;
    state.disableTarget = null;
    state.accountTarget = null;
    state.signin = null;
    elements["claude-plan"].value = "";
    stopSigninStream();
    elements["claude-signin-status"].textContent = "";
    if (elements["claude-signin-dialog"].open) elements["claude-signin-dialog"].close();
    if (elements["claude-action-dialog"].open) elements["claude-action-dialog"].close();
    elements["account-count"].textContent = "—";
    elements["account-count-note"].textContent = "البيانات غير معروضة";
    elements["active-account"].textContent = "غير معلوم";
    elements["view-time"].textContent = "لم يُحدّث";
    elements["signin-state"].textContent = "حالة الدخول غير معلومة";
    elements.models.replaceChildren(node("p", "النماذج المهيّأة غير معروضة.", "muted"));
    elements["account-list"].replaceChildren(node("p", "لا تتوفر حسابات مقروءة حاليًا.", "empty-copy"));
    elements["account-page"].textContent = "لم تُقرأ الحسابات.";
    elements["account-select"].replaceChildren(new Option("كل الحسابات في الصفحة", ""));
    for (const tile of elements["provider-grid"].querySelectorAll("button")) {
      tile.querySelector(".provider-caption").textContent = "لم يُقرأ الآن";
    }
    controls();
  }

  function selectProvider(provider) {
    if (typeof provider !== "string" || !Object.hasOwn(PROVIDERS, provider)) throw new RequestRefused();
    state.provider = provider;
    state.account = "";
    elements["provider-select"].value = provider;
    for (const tile of elements["provider-grid"].querySelectorAll("button")) {
      const selected = tile.dataset.provider === provider;
      tile.classList.toggle("selected", selected);
      tile.setAttribute("aria-pressed", String(selected));
    }
    clearPrivate();
  }

  let scalarTail = Promise.resolve();
  function jsonRequest(path, method = "GET", body = null, signal = state.controller?.signal, exact = false) {
    const pending = scalarTail.then(() => jsonRequestNow(path, method, body, signal, exact));
    scalarTail = pending.then(() => undefined, () => undefined);
    return pending;
  }

  async function jsonRequestNow(path, method, body, signal, exact) {
    const headers = { Accept: "application/json" };
    if (method !== "GET") headers["Content-Type"] = "application/json";
    if (method !== "GET" && path !== PAIR_ROUTE) {
      if (!state.csrf) throw new RequestRefused(403);
      headers["X-Trader-CSRF"] = state.csrf;
    }
    const response = await fetch(path, {
      method, headers, body, credentials: "same-origin", cache: "no-store",
      redirect: "error", signal,
    });
    const pageChanged = exact && method === "GET" && path.startsWith("/api/v1/market/symbols?")
      && response.status === 409;
    const claudeConflict = response.status === 409
      && (path.startsWith(CLAUDE_ROUTE + "/") || path.startsWith(CLAUDE_ROUTE + "?"));
    if (!response.ok && !pageChanged && !claudeConflict) throw new RequestRefused(response.status);
    if (response.headers.get("content-type")?.split(";", 1)[0].trim() !== "application/json") {
      throw new RequestRefused();
    }
    if (!response.body) throw new RequestRefused();
    const reader = response.body.getReader();
    const chunks = [];
    let length = 0;
    try {
      while (true) {
        const part = await reader.read();
        if (part.done) break;
        length += part.value.byteLength;
        if (length > FRAME_BYTES) throw new RequestRefused();
        chunks.push(part.value);
      }
    } finally {
      try { await reader.cancel(); } catch { /* Preserve the original request failure. */ }
      reader.releaseLock();
    }
    const bytes = new Uint8Array(length);
    let offset = 0;
    for (const chunk of chunks) {
      bytes.set(chunk, offset);
      offset += chunk.byteLength;
    }
    const text = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
    const value = exact ? exactMarketJson(text) : JSON.parse(text);
    if (pageChanged) {
      if (value?.code === "MARKET_PAGE_CHANGED" && Object.keys(value).length === 1) {
        throw new PageRevisionChanged(409);
      }
      throw new RequestRefused(409);
    }
    if (claudeConflict) {
      if (value?.error === "UNAVAILABLE" && Object.keys(value).length === 1) throw new ClaudeUnavailable(409);
      throw new RequestRefused(409);
    }
    return value;
  }

  function privateView(value) {
    if (!value || value.schema_version !== 1 || value.provider_id !== state.provider
        || value.dispatch_capability !== "UNVERIFIED" || !sha256(value.journal_tip)
        || !value.settings || !sha256(value.settings.sha256)
        || !Array.isArray(value.accounts) || value.accounts.length > PAGE_ROWS
        || !value.models || !Number.isInteger(value.total_accounts) || value.total_accounts < 0
        || (value.active !== null && !accountId(value.active?.account_id))
        || (value.signin !== null && typeof value.signin?.state !== "string")
        || (value.next_after_account_id !== null
          && !accountId(value.next_after_account_id))) throw new RequestRefused();
    for (const role of ["forecaster", "advisor", "final"]) {
      if (value.models[role] !== null && typeof value.models[role] !== "string") throw new RequestRefused();
    }
    for (const account of value.accounts) {
      if (!account || account.provider_id !== state.provider || !accountId(account.account_id)
          || !account.terms || account.identity?.email_state !== "UNKNOWN"
          || account.identity?.reason !== "NO_OBSERVATION"
          || (account.plan !== null && typeof account.plan !== "string")
          || (account.removed_utc_ns !== null && typeof account.removed_utc_ns !== "number")
          || (account.last_state !== null && typeof account.last_state?.display !== "string")) {
        throw new RequestRefused();
      }
    }
    // Retain the scoped sign-in identity separately from transient challenge material.
    const signin = value.signin;
    if (state.provider === CLAUDE && signin !== null
        && (!accountId(signin.account_id) || !signinId(signin.session_id))) throw new RequestRefused();
    return {
      accounts: value.accounts, total: value.total_accounts, models: value.models,
      active: value.active?.account_id ?? null, settingsSha: value.settings.sha256,
      journalTip: value.journal_tip, nextAfter: value.next_after_account_id,
      asOf: value.as_of_utc_ns, signinState: value.signin?.state ?? null,
      signinScope: state.provider === CLAUDE && signin !== null && !SIGNIN_FINAL.has(signin.state)
        ? { account: signin.account_id, session: signin.session_id, final: false, deadline: null, expiryUtc: null } : null,
    };
  }

  function claudeView(value) {
    if (value?.projection !== CLAUDE_PROJECTION || Object.keys(value).length !== 3
        || !Object.hasOwn(value, "view") || !Object.hasOwn(value, "provider_state")) throw new RequestRefused();
    const providerState = value.provider_state;
    if (providerState !== null && (typeof providerState?.state !== "string"
        || (providerState.until_utc_ns !== null && momentLabel(providerState.until_utc_ns) === null))) {
      throw new RequestRefused();
    }
    return { ...privateView(value.view), providerState };
  }

  function count(value) {
    return Number.isSafeInteger(value) && value >= 0
      ? new Intl.NumberFormat("en-US").format(value) : "غير متاح";
  }

  function momentLabel(value, timeZone = "Asia/Riyadh") {
    if (typeof value !== "number" || !Number.isFinite(value) || value < 0) return null;
    const date = new Date(Math.trunc(value / 1000000));
    if (!Number.isFinite(date.getTime())) return null;
    return new Intl.DateTimeFormat("ar-SA-u-nu-latn", {
      timeZone, hour: "2-digit", minute: "2-digit", day: "numeric", month: "short",
    }).format(date);
  }

  function utcMomentLabel(value) {
    const label = momentLabel(value, "UTC");
    return label === null ? null : label + " UTC";
  }

  function claudeRecordedState(fact, scope) {
    const row = node("span", "", "provider-caption");
    const label = fact && Object.hasOwn(CLAUDE_DISPLAY_LABELS, fact.display)
      ? CLAUDE_DISPLAY_LABELS[fact.display] : "غير معلوم";
    row.append(node("span", scope + ": " + label, "chip neutral"));
    const recorded = momentLabel(fact?.at_utc_ns);
    if (recorded !== null) row.append(" · سُجّلت في " + recorded);
    if (fact?.state === "QUOTA") {
      const reset = utcMomentLabel(fact.until_utc_ns);
      row.append(reset === null ? " · موعد تجدد الحصة غير معلوم" : " · موعد التجدد المسجّل: " + reset);
    }
    if (fact?.disabled_reason === "AUTH_METHOD") {
      const explanation = node("span", "Subscription integration unavailable through an officially supported mechanism.", "provider-caption");
      explanation.dir = "ltr";
      explanation.lang = "en";
      row.append(explanation, node("span", "دمج الاشتراك غير متاح عبر آلية مدعومة رسميًا.", "provider-caption"));
    }
    return row;
  }

  function claudeTile(caption, view) {
    const active = view.accounts.find((account) => account.account_id === view.active);
    caption.replaceChildren();
    if (view.providerState !== null || !view.active) {
      caption.append(claudeRecordedState(view.providerState, "آخر حالة للمزوّد"));
    }
    if (view.active) caption.append(claudeRecordedState(active?.last_state, "آخر حالة للحساب المفعّل"));
    const terms = node("span", "", "provider-caption");
    if (active) appendClaudeTerms(terms, active);
    else terms.textContent = "شروط الحساب المفعّل غير معلومة.";
    caption.append(terms);
  }

  function render(view) {
    elements["account-count"].textContent = count(view.total);
    elements["account-count-note"].textContent = "من عرض المزوّد المحدد";
    elements["active-account"].textContent = view.active ? "يوجد حساب مفعّل" : "لا يوجد";
    const asOf = momentLabel(view.asOf);
    elements["view-time"].textContent = asOf ? "وقت العرض: " + asOf : "وقت العرض غير متاح";
    elements["signin-state"].textContent = view.signinState
      ? "جلسة الدخول: " + text(view.signinState) : "لا توجد جلسة دخول معروضة";
    const modelLabels = { forecaster: "التوقع", advisor: "المشورة", final: "القرار النهائي" };
    elements.models.replaceChildren(...Object.entries(modelLabels).map(([key, label]) =>
      node("span", label + ": " + (view.models[key] === null ? "غير مهيّأ" : text(view.models[key])), "model-label")));
    const options = [new Option("كل الحسابات في الصفحة", "")];
    const accounts = view.accounts.map((account) => {
      const title = "حساب · " + account.account_id.slice(0, 8);
      options.push(new Option(title, account.account_id));
      const row = node("article", "", "account-row");
      const heading = node("h3", title);
      heading.dir = "auto";
      const details = node("div", "", "account-meta");
      details.append(node("span", "الخطة: " + (account.plan === null ? "غير مسجّلة" : text(account.plan))));
      const claude = state.provider === CLAUDE;
      if (claude) appendClaudeTerms(details, account);
      else details.append(node("span", "حالة الشروط: " + text(account.terms.status)));
      details.append(node("span", account.account_id === view.active ? "الحساب المفعّل" : "حساب مسجّل"));
      if (account.removed_utc_ns !== null) details.append(node("span", "أُزيل الحساب"));
      if (claude) details.append(claudeRecordedState(account.last_state, "آخر حالة مسجّلة"));
      else details.append(node("span", "آخر سجل: " + (account.last_state ? text(account.last_state.display) : "لا يوجد")));
      const identity = claude ? "البريد الإلكتروني: غير معروف" : "الهوية الحالية غير معلومة؛ آخر سجل لا يثبت الجاهزية.";
      row.append(heading, details, node("p", identity, "muted small"));
      if (claude && account.removed_utc_ns === null) row.append(claudeAccountButtons(account.account_id, view));
      return row;
    });
    elements["account-select"].replaceChildren(...options);
    elements["account-select"].value = state.account;
    elements["account-list"].replaceChildren(...(accounts.length ? accounts
      : [node("p", "لا توجد حسابات في الصفحة المقروءة.", "empty-copy")]));
    elements["account-page"].textContent = "الحسابات المعروضة: " + count(view.accounts.length)
      + " · الإجمالي: " + count(view.total) + (view.nextAfter ? " · توجد صفحة تالية" : "");
    for (const tile of elements["provider-grid"].querySelectorAll("button")) {
      const caption = tile.querySelector(".provider-caption");
      if (tile.dataset.provider === CLAUDE && state.provider === CLAUDE) {
        claudeTile(caption, view);
      } else {
        caption.textContent = tile.dataset.provider === state.provider
          ? "قُرئ العرض · الجاهزية غير متحققة" : "لم يُقرأ الآن";
      }
    }
    elements["device-state"].textContent = "قُبلت قراءة الجهاز الحالية";
    controls();
  }

  function appendClaudeTerms(details, account) {
    const terms = account.terms;
    details.append(
      node("span", "حالة الشروط: " + text(terms.status), "chip neutral"), " ",
      node("span", "مصدر الشروط: " + text(terms.source)), " ",
      node("span", "تاريخ مراجعة الشروط: " + text(terms.checked_utc)),
    );
    if (terms.warn === true) details.append(" ", node("span", "مراجعة الشروط قديمة", "chip neutral"));
  }

  function claudeButton(label, onClick) {
    const button = node("button", label, "button");
    button.type = "button";
    button.addEventListener("click", onClick);
    return button;
  }

  function claudeAccountButtons(account, view) {
    const actions = node("div", "", "card-actions");
    actions.append(claudeButton("دخول Claude", () => openSignin(account)));
    if (account !== view.active) {
      const label = view.active ? "التبديل إلى هذا الحساب" : "تفعيل الحساب";
      actions.append(claudeButton(label, () => openClaudeAction("activate", account)));
    }
    actions.append(
      claudeButton("تسجيل الخروج", () => openClaudeAction("signout", account)),
      claudeButton("إزالة الحساب", () => openClaudeAction("remove", account)),
    );
    return actions;
  }

  function ensureClaudeWrite() {
    if (state.provider !== CLAUDE || !state.view || !state.csrf) throw new RequestRefused(403);
  }

  async function claudeAction(path, action, body = {}, { method = "POST", account = null, session = null } = {}) {
    ensureClaudeWrite();
    const reply = await jsonRequest(CLAUDE_ROUTE + path, method, JSON.stringify(body));
    if (reply?.v !== 2 || reply.verb !== "brain.action" || reply.action !== action
        || reply.provider_id !== CLAUDE || !sha256(reply.journal_hash) || !sha256(reply.accounts_sha256)
        || !accountId(reply.account_id) || (account !== null && reply.account_id !== account)
        || !["APPLIED", "DEFERRED"].includes(reply.state)) throw new RequestRefused();
    if (action === "brain.signin.start") {
      if (!signinId(reply.session_id)) throw new RequestRefused();
    } else if (reply.session_id !== session) {
      throw new RequestRefused();
    }
    return reply;
  }

  function quotaReset(view, account) {
    const holds = [view.providerState, account?.last_state].filter((row) =>
      row?.state === "QUOTA" && (row.until_utc_ns === null || view.asOf < row.until_utc_ns));
    if (holds.length === 0) return undefined;
    return holds.some((row) => row.until_utc_ns === null)
      ? null : Math.max(...holds.map((row) => row.until_utc_ns));
  }

  function presentClaudeAction(target, previous, currentView = target.view) {
    const [title, detail] = ACCOUNT_ACTIONS[target.action];
    state.accountTarget = target;
    elements["claude-action-title"].textContent = title;
    elements["claude-action-detail"].textContent = detail;
    const switching = target.action === "activate";
    const reason = elements["claude-reason"];
    reason.value = "";
    reason.required = switching;
    elements["claude-reason-field"].hidden = !switching;
    const quota = switching && currentView.active ? quotaReset(currentView, previous) : undefined;
    const reset = utcMomentLabel(quota);
    elements["claude-quota-warning"].hidden = quota === undefined;
    elements["claude-quota-reset"].textContent = quota === undefined ? ""
      : (reset ? "موعد التجدد المسجّل: " + reset : "موعد التجدد غير معلوم.");
    elements["claude-quota-terms"].textContent = quota === undefined
      ? "" : "الشروط: " + text(previous?.terms.status);
    elements["claude-action-dialog"].showModal();
  }

  function openClaudeAction(action, account = null) {
    if (state.busy || state.provider !== CLAUDE || !state.view || !state.csrf) return;
    const target = { action, account, view: state.view };
    const active = state.view.active;
    const previous = state.view.accounts.find((row) => row.account_id === active);
    if (action !== "activate" || !active || previous) {
      presentClaudeAction(target, previous);
      return;
    }
    perform(async () => {
      const params = new URLSearchParams({ account_id: active, projection: CLAUDE_PROJECTION });
      const view = claudeView(await jsonRequest(CLAUDE_ROUTE + "?" + params));
      const old = view.accounts.find((row) => row.account_id === active);
      if (!old || view.active !== active) throw new RequestRefused();
      presentClaudeAction(target, old, view);
      notice("تمت قراءة آخر حالة للحساب المفعّل.");
    });
  }

  async function refreshAfterAction(message) {
    try {
      await loadView();
      notice(message);
    } catch (error) {
      clearPrivate();
      if (error instanceof RequestRefused && (error.status === 401 || error.status === 403)) {
        state.csrf = null;
        elements["device-state"].textContent = "يلزم التحقق من الجهاز";
      }
      notice(message + " تعذّر تحديث العرض؛ يمكن تحديثه يدويًا.", true);
    }
  }

  function clearChallenge() {
    state.signinDisplayRevision += 1;
    window.clearTimeout(state.signinExpiry);
    state.signinExpiry = null;
    const link = elements["claude-signin-link"];
    link.removeAttribute("href");
    link.hidden = true;
    const url = elements["claude-signin-url"];
    url.textContent = "";
    url.hidden = true;
    elements["claude-signin-copy"].hidden = true;
    elements["claude-signin-copy-status"].textContent = "";
    const device = elements["claude-signin-device"];
    device.textContent = "";
    device.hidden = true;
    elements["claude-signin-expiry"].textContent = "";
    elements["claude-signin-code"].value = "";
    elements["claude-signin-code-form"].hidden = true;
  }

  function stopSigninStream() {
    const controller = state.signinStream;
    state.signinStream = null;
    controller?.abort();
    clearChallenge();
  }

  function signinLink(value) {
    if (typeof value !== "string" || !/^https:\/\/[\x21-\x7e]+$/.test(value)) throw new RequestRefused();
    const url = new URL(value);
    if (!CLAUDE_HOSTS.has(url.hostname) || url.username || url.password || url.port) throw new RequestRefused();
    return url.href;
  }

  function expireSigninChallenge() {
    clearChallenge();
    elements["claude-signin-status"].textContent = "انتهت صلاحية رمز الدخول. حدّث حالة الجلسة.";
    controls();
  }

  function usableSigninChallenge(scope) {
    if (!scope || state.signin !== scope || scope.final
        || !elements["claude-signin-dialog"].open) return false;
    if (scope.deadline !== null && performance.now() >= scope.deadline) {
      expireSigninChallenge();
      return false;
    }
    return true;
  }

  function showSigninCountdown(scope, expiryLabel) {
    if (!usableSigninChallenge(scope)) return;
    const remaining = scope.deadline === null ? null : scope.deadline - performance.now();
    const output = elements["claude-signin-expiry"];
    if (expiryLabel === null) {
      output.textContent = "موعد انتهاء صلاحية الدخول غير معلوم.";
    } else {
      const seconds = Math.max(0, Math.ceil(remaining / 1000));
      const countdown = Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
      output.textContent = "الوقت المتبقي تقديريًا: " + countdown + " · ينتهي في " + expiryLabel;
    }
    if (remaining !== null) {
      state.signinExpiry = window.setTimeout(
        () => showSigninCountdown(scope, expiryLabel), Math.min(1000, Math.max(0, remaining)),
      );
    }
  }

  function showSignin(value, scope, asOf, began, codeSubmissions = null) {
    if (!value || value.provider_id !== CLAUDE || value.account_id !== scope.account
        || value.session_id !== scope.session || !Object.hasOwn(SIGNIN_LABELS, value.state)
        || typeof value.challenge_expired !== "boolean" || typeof value.needs_paste !== "boolean"
        || momentLabel(asOf) === null
        || (value.expires_utc_ns !== null && momentLabel(value.expires_utc_ns) === null)
        || (value.user_code !== null && (typeof value.user_code !== "string"
          || !/^[A-Za-z0-9-]{4,32}$/.test(value.user_code)))) throw new RequestRefused();
    clearChallenge();
    scope.final = SIGNIN_FINAL.has(value.state);
    const submittedAt = scope.challengeFence?.codeSubmissions;
    // The Core may coalesce CODE_SUBMITTED into a fresh WAITING_USER.
    const observedSubmission = codeSubmissions !== null && submittedAt !== undefined
      && (submittedAt === null || codeSubmissions > submittedAt);
    scope.codeSubmissions = codeSubmissions;
    if (scope.final || observedSubmission) scope.challengeFence = null;
    if (scope.challengeFence && value.state === "WAITING_USER") {
      controls();
      return;
    }
    elements["signin-state"].textContent = "جلسة الدخول: " + value.state;
    const status = elements["claude-signin-status"];
    status.textContent = SIGNIN_LABELS[value.state];
    const expiry = value.expires_utc_ns;
    const deadline = expiry === null ? null : began + Math.floor((expiry - asOf) / 1000000);
    // A refresh of the same native deadline cannot move the existing countdown later.
    scope.deadline = scope.expiryUtc === expiry && scope.deadline !== null && deadline !== null
      ? Math.min(scope.deadline, deadline) : deadline;
    scope.expiryUtc = expiry;
    if (scope.final) {
      controls();
      return;
    }
    if (value.challenge_expired) {
      expireSigninChallenge();
      return;
    }
    if (!usableSigninChallenge(scope) || value.state !== "WAITING_USER") {
      controls();
      return;
    }
    if (value.url !== null) {
      const href = signinLink(value.url);
      const link = elements["claude-signin-link"];
      const url = elements["claude-signin-url"];
      link.href = href;
      link.hidden = false;
      url.textContent = href;
      url.hidden = false;
      elements["claude-signin-copy"].hidden = false;
    }
    if (value.user_code !== null) {
      const device = elements["claude-signin-device"];
      device.textContent = value.user_code;
      device.hidden = false;
    }
    elements["claude-signin-code-form"].hidden = !value.needs_paste || value.state !== "WAITING_USER";
    showSigninCountdown(scope, momentLabel(expiry));
    controls();
  }

  function showSigninDialog(message) {
    clearChallenge();
    elements["claude-signin-status"].textContent = message;
    if (!elements["claude-signin-dialog"].open) elements["claude-signin-dialog"].showModal();
    controls();
  }

  async function readSignin() {
    const scope = state.signin;
    if (!scope || state.provider !== CLAUDE) throw new RequestRefused();
    // This explicit fallback aborts the previous reader before requesting a fresh snapshot.
    if (state.signinStream) stopSigninStream();
    const began = performance.now();
    const query = new URLSearchParams({ account_id: scope.account, session_id: scope.session });
    const reply = await jsonRequest(CLAUDE_ROUTE + "?" + query);
    if (state.signin !== scope || !elements["claude-signin-dialog"].open) return;
    const view = privateView(reply);
    scope.challengeFence = null;
    showSignin(reply.signin, scope, view.asOf, began);
    if (scope.final) {
      await refreshAfterAction("قُرئت الحالة النهائية لجلسة الدخول.");
    } else {
      notice("قُرئت حالة جلسة الدخول.");
    }
  }

  function streamSigninEvent(scope, payload, sequence, requestId, codeSubmissions) {
    const event = JSON.parse(payload);
    if (event?.v !== 2 || event.verb !== "brain.signin.view" || event.projection !== "private-signin/v1"
        || event.provider_id !== CLAUDE || event.account_id !== scope.account
        || event.session_id !== scope.session || event.sequence !== sequence
        || !Number.isSafeInteger(event.code_submissions) || event.code_submissions < 0
        || (event.signin !== null && codeSubmissions !== null && event.code_submissions < codeSubmissions)
        || typeof event.terminal !== "boolean" || momentLabel(event.as_of_utc_ns) === null
        || typeof event.request_id !== "string" || !/^[a-f0-9]{32}$/.test(event.request_id)
        || (requestId !== null && event.request_id !== requestId)
        || event.terminal !== (event.signin === null || SIGNIN_FINAL.has(event.signin?.state))) {
      throw new RequestRefused();
    }
    return event;
  }

  async function readSigninStream(scope, controller) {
    const query = new URLSearchParams({ account_id: scope.account, session_id: scope.session, stream: "signin" });
    const response = await fetch(CLAUDE_ROUTE + "?" + query, {
      credentials: "same-origin", cache: "no-store", redirect: "error",
      signal: controller.signal, headers: { Accept: "text/event-stream" },
    });
    if (!response.ok) throw new RequestRefused(response.status);
    if (response.headers.get("content-type")?.split(";", 1)[0].trim() !== "text/event-stream"
        || !response.body) throw new RequestRefused();
    const reader = response.body.getReader(), decoder = new TextDecoder("utf-8", { fatal: true });
    const encoder = new TextEncoder();
    let buffer = "", sequence = 0, requestId = null, codeSubmissions = null;
    try {
      while (true) {
        const part = await reader.read();
        if (state.signinStream !== controller || state.signin !== scope
            || !elements["claude-signin-dialog"].open) return;
        if (part.done) throw new RequestRefused();
        buffer += decoder.decode(part.value, { stream: true });
        let end;
        while ((end = buffer.indexOf("\n\n")) >= 0) {
          const frame = buffer.slice(0, end);
          buffer = buffer.slice(end + 2);
          if (!frame.startsWith(SIGNIN_FRAME_PREFIX) || frame.length > SSE_FRAME_BYTES) {
            throw new RequestRefused();
          }
          const payload = frame.slice(SIGNIN_FRAME_PREFIX.length);
          if (payload.includes("\n") || payload.includes("\r") || encoder.encode(payload).byteLength > FRAME_BYTES) {
            throw new RequestRefused();
          }
          const event = streamSigninEvent(scope, payload, sequence, requestId, codeSubmissions);
          sequence += 1;
          requestId = event.request_id;
          if (event.signin !== null) {
            codeSubmissions = event.code_submissions;
            showSignin(event.signin, scope, event.as_of_utc_ns, performance.now(), codeSubmissions);
          } else {
            clearChallenge();
            elements["claude-signin-status"].textContent = "حالة جلسة الدخول غير متاحة.";
          }
          if (event.terminal) {
            if (buffer.length) throw new RequestRefused();
            scope.refreshPending = scope.final;
            return;
          }
        }
        if (buffer.length > SSE_FRAME_BYTES) throw new RequestRefused();
      }
    } finally {
      buffer = "";
      try { await reader.cancel(); } catch { /* The actual stream has already closed. */ }
      reader.releaseLock();
    }
  }

  function refreshTerminalSignin(scope) {
    if (!scope?.refreshPending || state.busy || state.signinStream || state.signin !== scope
        || state.provider !== CLAUDE || !elements["claude-signin-dialog"].open) return;
    scope.refreshPending = false;
    void perform(() => refreshAfterAction("قُرئت الحالة النهائية لجلسة الدخول."));
  }

  function startSigninStream(scope) {
    stopSigninStream();
    const controller = state.signinStream = new AbortController();
    controls();
    void readSigninStream(scope, controller).catch((error) => {
      if (state.signinStream !== controller) return;
      clearChallenge();
      if (error instanceof RequestRefused && (error.status === 401 || error.status === 403)) {
        state.csrf = null;
        clearPrivate();
        elements["device-state"].textContent = "يلزم التحقق من الجهاز";
      } else {
        elements["claude-signin-status"].textContent = "توقف بث حالة الدخول. يمكنك تحديث الحالة يدويًا.";
      }
    }).finally(() => {
      if (state.signinStream !== controller) return;
      stopSigninStream();
      controls();
      refreshTerminalSignin(scope);
    });
  }

  function openSignin(account) {
    if (state.busy || state.provider !== CLAUDE || !state.view) return;
    const current = state.signin?.account === account ? state.signin : state.view.signinScope;
    if (current?.account === account && !current.final) {
      state.signin = current;
      showSigninDialog("بانتظار حالة جلسة الدخول من Core.");
      startSigninStream(current);
      return;
    }
    perform(async () => {
      const reply = await claudeAction("/accounts/" + account + "/signin", "brain.signin.start", {}, { account });
      state.signin = { account, session: reply.session_id, final: false, deadline: null, expiryUtc: null };
      showSigninDialog(SIGNIN_LABELS.STARTING);
      startSigninStream(state.signin);
      notice("سُجّل طلب بدء تسجيل الدخول.");
    }, true);
  }

  async function loadView(next = false) {
    const query = new URLSearchParams();
    if (state.account) query.set("account_id", state.account);
    if (next) {
      if (!state.view?.nextAfter || state.account) throw new RequestRefused();
      query.set("after_account_id", state.view.nextAfter);
      query.set("expected_journal_tip", state.view.journalTip);
    }
    if (state.provider === CLAUDE) query.set("projection", CLAUDE_PROJECTION);
    const suffix = query.size ? "?" + query.toString() : "";
    const value = await jsonRequest(BRAINS_ROUTE + state.provider + suffix);
    state.view = state.provider === CLAUDE ? claudeView(value) : privateView(value);
    render(state.view);
  }

  async function perform(action, mutation = false, signinOperation = false) {
    if (state.busy) return;
    state.busy = true;
    state.controller = new AbortController();
    controls();
    notice("جارٍ تنفيذ الطلب…");
    try {
      await action();
    } catch (error) {
      if (error instanceof RequestRefused && (error.status === 401 || error.status === 403)) {
        clearPrivate();
        state.csrf = null;
        elements["device-state"].textContent = "يلزم التحقق من الجهاز";
        notice("تعذّر قبول الطلب. تحقّق من إقران هذا الجهاز وصلاحية وصوله.", true);
      } else if (error instanceof ClaudeUnavailable) {
        const message = "إجراء Claude غير متاح حاليًا.";
        clearChallenge();
        if (signinOperation && state.signin) elements["claude-signin-status"].textContent = message;
        notice(message, true);
      } else if (signinOperation && state.signin) {
        if (!state.signin.final && (!mutation || state.signin.challengeFence || !state.signinStream)) {
          clearChallenge();
          elements["claude-signin-status"].textContent = mutation
            ? "لم تتأكد نتيجة الطلب. حدّث حالة الجلسة قبل إعادة المحاولة."
            : "حالة جلسة الدخول غير متاحة الآن. يمكنك تحديثها يدويًا.";
        }
        notice("تعذّر تأكيد حالة جلسة الدخول.", true);
      } else if (mutation) {
        clearPrivate();
        notice("لم تتأكد نتيجة الطلب. حدّث العرض قبل محاولة جديدة يدويًا.", true);
      } else {
        clearPrivate();
        notice("البيانات غير متاحة الآن. لا توجد نتيجة بديلة محفوظة؛ يمكنك التحديث يدويًا.", true);
      }
    } finally {
      state.controller.abort();
      state.controller = null;
      state.busy = false;
      controls();
      refreshTerminalSignin(state.signin);
    }
  }

  function clearDiscussions() {
    elements["discussion-source"].textContent = "\u0627\u0644\u0645\u0635\u062f\u0631 \u063a\u064a\u0631 \u0645\u0642\u0631\u0648\u0621";
    elements["discussion-list"].replaceChildren(node("p",
      "\u0627\u0644\u0633\u062c\u0644 \u063a\u064a\u0631 \u0645\u062a\u0627\u062d \u062d\u0627\u0644\u064a\u064b\u0627.", "empty-copy"));
  }

  function paperOrigin(origin) {
    return origin === undefined || (origin && origin.book === "PAPER"
      && Number.isSafeInteger(origin.settings_generation) && origin.settings_generation > 0
      && sha256(origin.settings_record_hash) && sha256(origin.settings_sha256));
  }

  function samePaperOrigin(left, right) {
    return left === right || (left && right && left.book === right.book
      && left.settings_generation === right.settings_generation
      && left.settings_record_hash === right.settings_record_hash
      && left.settings_sha256 === right.settings_sha256);
  }

  function discussionView(envelope) {
    if (!envelope || envelope.projection !== "private-discussion/v1"
        || Object.keys(envelope).length !== 2) throw new RequestRefused();
    const view = envelope.view;
    if (!view || Object.keys(view).length !== 4 || !sha256(view.source_tip_hash)
        || !Number.isSafeInteger(view.source_entry_count) || view.source_entry_count < 0
        || !Number.isSafeInteger(view.total) || view.total < 0
        || view.total > view.source_entry_count || !Array.isArray(view.rows)
        || view.rows.length > PAGE_ROWS || view.rows.length > view.total
        || (view.rows.length === 0 && view.total !== 0)) throw new RequestRefused();
    for (const row of view.rows) {
      if (!row || typeof row.episode_id !== "string" || typeof row.cycle_id !== "string"
          || typeof row.symbol !== "string" || typeof row.pack_ref !== "string"
          || (row.opening !== null && (!row.opening || !sha256(row.opening.source_record_hash)
            || !Number.isInteger(row.opening.at_utc_ns) || row.opening.at_utc_ns < 0
            || !sha256(row.opening.started_record_hash) || !sha256(row.opening.candidate_record_hash)
            || !row.opening.opened || !row.opening.deadline
            || !paperOrigin(row.opening.final_origin)))) {
        throw new RequestRefused();
      }
      const decision = row.decision;
      if (decision === null) continue;
      if (!decision || !sha256(decision.source_record_hash)
          || typeof decision.decision_id !== "string"
          || typeof decision.at_utc_ns !== "number" || !Number.isInteger(decision.at_utc_ns)
          || decision.at_utc_ns < 0 || ![1, 2, 3].includes(decision.version)
          || (decision.version < 3 && (row.opening !== null || decision.published !== null
            || decision.final_origin !== undefined
            || decision.episode_opened_record_hash !== null || decision.final_call_record_hash !== null))
          || (decision.version === 3 && (!row.opening || decision.mode !== "EARLY" || decision.book !== null
            || !decision.published || decision.episode_opened_record_hash !== row.opening.source_record_hash
            || !paperOrigin(decision.final_origin)
            || !samePaperOrigin(decision.final_origin, row.opening.final_origin)
            || (decision.final_call_record_hash !== null && !sha256(decision.final_call_record_hash))
            || (decision.outcome?.final && decision.final_call_record_hash === null)))
          || (decision.version === 1 && (decision.mode !== "EARLY" || decision.book !== null))
          || (decision.version === 2 && (decision.mode !== null
            || !["PAPER", "SIMULATION"].includes(decision.book)))
          || !decision.outcome || decision.outcome.symbol !== row.symbol
          || decision.outcome.pack_ref !== row.pack_ref
          || !["DECIDED", "NO_DECISION"].includes(decision.outcome.kind)
          || (decision.outcome.kind === "DECIDED" && (![
            "ENTER_LONG", "ENTER_SHORT", "NO_TRADE"].includes(decision.outcome.action)
            || decision.outcome.reason !== null))
          || (decision.outcome.kind === "NO_DECISION" && (decision.outcome.action !== null
            || !["AI_UNAVAILABLE", "MALFORMED_AI_RESPONSE", "LATE", "STALE_MOVED"]
              .includes(decision.outcome.reason)))) throw new RequestRefused();
    }
    return view;
  }

  async function readDiscussions() {
    // This independent scalar read does not own the existing Claude stream.
    try {
      clearDiscussions();
      const view = discussionView(await jsonRequest("/api/v1/decisions"));
      renderDiscussions(view);
      notice("\u0627\u0643\u062a\u0645\u0644\u062a \u0642\u0631\u0627\u0621\u0629 \u0633\u062c\u0644 \u0627\u0644\u0645\u0646\u0627\u0642\u0634\u0627\u062a.");
    } catch (error) {
      if (error instanceof RequestRefused && (error.status === 401 || error.status === 403)) throw error;
      clearDiscussions();
      notice("\u0633\u062c\u0644 \u0627\u0644\u0645\u0646\u0627\u0642\u0634\u0627\u062a \u063a\u064a\u0631 \u0645\u062a\u0627\u062d \u0627\u0644\u0622\u0646. \u064a\u0645\u0643\u0646\u0643 \u0625\u0639\u0627\u062f\u0629 \u0627\u0644\u0642\u0631\u0627\u0621\u0629 \u064a\u062f\u0648\u064a\u064b\u0627.", true);
    }
  }

  function renderDiscussions(view) {
    const rows = view.rows.map((row) => {
      const item = node("article", "", "account-row");
      item.append(node("h3", row.symbol + " \u00b7 " + row.episode_id, "model-label"));
      item.append(node("p", "\u0627\u0644\u062f\u0648\u0631\u0629: " + row.cycle_id, "model-label"));
      const decision = row.decision;
      if (row.opening !== null) item.append(node("p", "وقت فتح المناقشة: "
        + (utcMomentLabel(row.opening.at_utc_ns) ?? "غير معلوم"), "muted small"));
      if (decision?.published) item.append(node("p", "وقت النشر من المصدر: "
        + (utcMomentLabel(decision.published.observation?.host_utc_ns) ?? "غير معلوم"), "muted small"));
      if (decision === null) item.append(node("p", "\u0627\u0644\u0642\u0631\u0627\u0631 \u063a\u064a\u0631 \u0645\u0633\u062c\u0644.", "muted"));
      else {
        item.append(node("p", "\u0646\u062a\u064a\u062c\u0629 \u0645\u0633\u062c\u0644\u0629: " + decision.outcome.kind
          + " \u00b7 " + text(decision.outcome.action ?? decision.outcome.reason), "model-label"));
        item.append(node("p", "\u0648\u0642\u062a \u0627\u0644\u0633\u062c\u0644: "
          + (utcMomentLabel(decision.at_utc_ns) ?? "\u063a\u064a\u0631 \u0645\u0639\u0644\u0648\u0645"), "muted small"));
        item.append(node("p", "\u0627\u0644\u0633\u064a\u0627\u0642 \u0627\u0644\u0645\u0633\u062c\u0644: "
          + (decision.final_origin?.book === "PAPER" ? "مصدر قرار PAPER" : text(decision.mode ?? decision.book)),
          "model-label"));
        item.append(node("p", decision.source_record_hash, "model-label"));
      }
      if (row.opening === null) item.append(node("p", "\u0648\u0642\u062a \u0627\u0644\u0641\u062a\u062d \u0648\u0627\u0644\u0646\u0634\u0631 \u0648\u0627\u0644\u062c\u0648\u0644\u0627\u062a: \u063a\u064a\u0631 \u0645\u0639\u0644\u0648\u0645.", "muted small"));
      return item;
    });
    elements["discussion-source"].textContent = "\u0627\u0644\u0645\u0639\u0631\u0648\u0636: " + count(rows.length)
      + " \u00b7 \u0625\u062c\u0645\u0627\u0644\u064a \u0627\u0644\u0645\u0633\u062c\u0644: " + count(view.total)
      + " \u00b7 \u0642\u064a\u0648\u062f \u0627\u0644\u0645\u0635\u062f\u0631: " + count(view.source_entry_count)
      + " \u00b7 " + view.source_tip_hash;
    elements["discussion-list"].replaceChildren(...(rows.length ? rows : [node("p",
      "\u0644\u0627 \u062a\u0648\u062c\u062f \u0642\u0631\u0627\u0631\u0627\u062a \u0645\u0633\u062c\u0644\u0629 \u0641\u064a \u0627\u0644\u0645\u0635\u062f\u0631 \u0627\u0644\u0645\u062a\u062d\u0642\u0642.", "empty-copy")]));
  }

  elements["discussion-refresh"].addEventListener("click", () => perform(readDiscussions));

  const BOOK_ROUTE = "/api/v1/brain/book";
  const BOOK_LABELS = Object.freeze({PREDICT_ONLY: "التنبؤ فقط", PAPER: "تداول ورقي"});
  function showBook(reply) {
    if (!reply || Object.keys(reply).length !== 2 || !Object.hasOwn(BOOK_LABELS, reply.book)
        || !sha256(reply.settings_sha256)) throw new RequestRefused();
    state.book = reply;
    elements["book-choice"].value = reply.book;
    elements["book-state"].textContent = "الإعداد المسجّل: " + BOOK_LABELS[reply.book];
  }
  elements["book-refresh"].addEventListener("click", () => perform(async () => {
    showBook(await jsonRequest(BOOK_ROUTE));
  }));
  elements["book-form"].addEventListener("submit", (event) => {
    event.preventDefault();
    const book = elements["book-choice"].value;
    const original = state.book;
    if (!state.csrf || !original || !Object.hasOwn(BOOK_LABELS, book)) return;
    perform(async () => {
      if (state.book !== original) throw new RequestRefused();
      const reply = await jsonRequest(BOOK_ROUTE, "POST",
        JSON.stringify({ book, if_settings_sha256: original.settings_sha256 }));
      if (reply?.book !== book) throw new RequestRefused();
      showBook(reply);
      notice("حُفظ اختيار وضع القرار. ستظل شروط جودة القرار وإدارة المخاطر مطلوبة.");
    }, true);
  });

  elements.refresh.addEventListener("click", () => perform(async () => {
    await loadView();
    notice("تمت قراءة العرض الخاص. جاهزية التنفيذ تبقى غير متحققة.");
  }));
  elements["provider-select"].addEventListener("change", (event) => {
    selectProvider(event.target.value);
    elements.refresh.click();
  });
  for (const tile of elements["provider-grid"].querySelectorAll("button")) {
    tile.addEventListener("click", () => {
      selectProvider(tile.dataset.provider);
      elements.refresh.click();
    });
  }
  elements["account-select"].addEventListener("change", (event) => {
    state.account = event.target.value;
    elements.refresh.click();
  });
  elements["next-page"].addEventListener("click", () => perform(async () => {
    await loadView(true);
    notice("تمت قراءة الصفحة التالية من المصدر نفسه.");
  }));
  elements["pair-form"].addEventListener("submit", (event) => {
    event.preventDefault();
    const body = JSON.stringify({ code: elements["pair-code"].value });
    elements["pair-code"].value = "";
    perform(async () => {
      const reply = await jsonRequest(PAIR_ROUTE, "POST", body);
      if (!reply || Object.keys(reply).length !== 1 || typeof reply.csrf !== "string"
          || !CSRF.test(reply.csrf)) throw new RequestRefused();
      state.csrf = reply.csrf;
      await loadView();
      notice("تم إقران الجهاز وقراءة العرض الخاص.");
      window.dispatchEvent(new Event("portal-paired"));
    }, true);
  });
  elements["claude-add-form"].addEventListener("submit", (event) => {
    event.preventDefault();
    const plan = elements["claude-plan"].value;
    if (!CLAUDE_PLANS.has(plan)) return;
    perform(async () => {
      const reply = await claudeAction("/accounts", "brain.account.add", { plan });
      state.account = reply.account_id;
      elements["claude-plan"].value = "";
      await refreshAfterAction("سُجّل طلب إضافة الحساب.");
    }, true);
  });
  elements["claude-enable"].addEventListener("click", () => openClaudeAction("enable"));
  elements["claude-test"].addEventListener("click", () => openClaudeAction("test"));
  elements["claude-action-close"].addEventListener("click", () => elements["claude-action-dialog"].close());
  elements["claude-action-dialog"].addEventListener("close", () => { state.accountTarget = null; });
  elements["claude-action-form"].addEventListener("submit", (event) => {
    event.preventDefault();
    const target = state.accountTarget;
    const reason = elements["claude-reason"].value;
    if (!target || (target.action === "activate" && !SWITCH_REASONS.has(reason))) return;
    state.accountTarget = null;
    elements["claude-action-dialog"].close();
    perform(async () => {
      ensureClaudeWrite();
      if (target.view !== state.view) throw new RequestRefused();
      const { action, account } = target;
      if (action === "enable" || action === "test") {
        const reply = await jsonRequest(CLAUDE_ROUTE + "/" + action, "POST",
          JSON.stringify({ if_settings_sha256: target.view.settingsSha }));
        if (reply?.v !== 2 || reply.verb !== "brain.reply"
            || reply.dispatch_capability !== "UNVERIFIED" || !sha256(reply.settings_sha256)
            || !["APPLIED", "CURRENT"].includes(reply.state)) throw new RequestRefused();
        const message = action === "test" ? "أُرسل طلب اختبار الاتصال. نتيجة الاختبار تُقرأ من حالة الحساب."
          : "سُجّل طلب تمكين Claude. تُقرأ الجاهزية من حالة الحساب.";
        await refreshAfterAction(message);
        return;
      }
      const base = "/accounts/" + account;
      const reply = action === "remove"
        ? await claudeAction(base, "brain.account.remove", {}, { method: "DELETE", account })
        : await claudeAction(base + "/" + action, "brain.account." + action,
          action === "activate" ? { switch_reason: reason } : {}, { account });
      if (action === "remove" && state.account === account) state.account = "";
      let message = reply.state === "DEFERRED"
        ? "سُجّل الطلب وأُجّل تنفيذه. حدّث العرض لمتابعة الحالة."
        : "سُجّل طلب " + ACCOUNT_ACTIONS[action][0] + ".";
      if (action === "activate" && reply.state === "DEFERRED") {
        const effective = momentLabel(reply.effective_utc_ns);
        message = "سُجّل طلب التبديل وأُجّل. " + (effective
          ? "وقت النفاذ المسجّل: " + effective : "وقت النفاذ غير معلوم.");
      }
      await refreshAfterAction(message);
    }, true);
  });
  elements["claude-signin-refresh"].addEventListener("click", () => perform(readSignin, false, true));
  elements["claude-signin-link"].addEventListener("click", (event) => {
    if (!usableSigninChallenge(state.signin) || event.currentTarget.hidden) event.preventDefault();
  });
  function showSigninCopyResult(scope, revision, copied) {
    if (state.signinDisplayRevision !== revision || !usableSigninChallenge(scope)) return;
    elements["claude-signin-copy-status"].textContent = copied
      ? "نُسخ رابط الدخول." : "تعذّر نسخ الرابط. يمكنك تحديد عنوانه الظاهر ونسخه.";
  }

  elements["claude-signin-copy"].addEventListener("click", () => {
    const scope = state.signin;
    if (!usableSigninChallenge(scope) || elements["claude-signin-link"].hidden) return;
    const revision = state.signinDisplayRevision;
    try {
      navigator.clipboard.writeText(elements["claude-signin-link"].href).then(
        () => showSigninCopyResult(scope, revision, true),
        () => showSigninCopyResult(scope, revision, false),
      );
    } catch {
      showSigninCopyResult(scope, revision, false);
    }
  });
  elements["claude-signin-code-form"].addEventListener("submit", (event) => {
    event.preventDefault();
    const scope = state.signin;
    const input = elements["claude-signin-code"];
    const code = input.value;
    input.value = "";
    if (state.busy || !usableSigninChallenge(scope)) return;
    if (elements["claude-signin-code-form"].hidden || !PASTE_CODE.test(code)) {
      elements["claude-signin-status"].textContent = "لم يُرسل الرمز. تحقق من الرمز وصلاحية جلسة الدخول.";
      return;
    }
    const fence = { codeSubmissions: scope.codeSubmissions ?? null };
    scope.challengeFence = fence;
    clearChallenge();
    elements["claude-signin-status"].textContent = "جارٍ إرسال الرمز.";
    perform(async () => {
      await claudeAction("/signin/" + scope.session + "/code", "brain.signin.code", { code },
        { account: scope.account, session: scope.session });
      if (state.signin === scope && scope.challengeFence === fence) {
        elements["claude-signin-status"].textContent = SIGNIN_LABELS.CODE_SUBMITTED;
      }
      notice("سُجّل إرسال الرمز.");
    }, true, true);
  });
  elements["claude-signin-cancel"].addEventListener("click", () => {
    const scope = state.signin;
    if (!scope || scope.final || state.busy) return;
    scope.challengeFence = "cancel";
    clearChallenge();
    elements["claude-signin-status"].textContent = "جارٍ طلب إلغاء تسجيل الدخول.";
    perform(async () => {
      await claudeAction("/signin/" + scope.session + "/cancel", "brain.signin.cancel", {},
        { account: scope.account, session: scope.session });
      if (state.signin === scope && scope.challengeFence === "cancel") {
        elements["claude-signin-status"].textContent = "سُجّل طلب الإلغاء. بانتظار حالة الجلسة.";
      }
      notice("سُجّل طلب إلغاء تسجيل الدخول.");
    }, true, true);
  });
  elements["claude-signin-close"].addEventListener("click", () => {
    stopSigninStream();
    elements["claude-signin-dialog"].close();
  });
  elements["claude-signin-dialog"].addEventListener("cancel", (event) => {
    if (state.busy) event.preventDefault();
    else stopSigninStream();
  });
  elements["claude-signin-dialog"].addEventListener("close", () => {
    if (!elements["claude-signin-dialog"].open) stopSigninStream();
    elements["claude-signin-status"].textContent = "";
  });
  elements["disable-open"].addEventListener("click", () => {
    if (!state.view || !state.csrf || state.busy) return;
    state.disableTarget = Object.freeze({ provider: state.provider, sha: state.view.settingsSha });
    elements["disable-provider"].textContent = PROVIDERS[state.provider];
    elements["disable-confirm"].value = "";
    elements["disable-dialog"].showModal();
    elements["disable-confirm"].focus();
  });
  elements["disable-cancel"].addEventListener("click", () => elements["disable-dialog"].close());
  elements["disable-form"].addEventListener("submit", (event) => {
    event.preventDefault();
    if (elements["disable-confirm"].value !== "تعطيل") {
      elements["disable-confirm"].setCustomValidity("اكتب تعطيل كما تظهر.");
      elements["disable-confirm"].reportValidity();
      return;
    }
    const target = state.disableTarget;
    elements["disable-dialog"].close();
    perform(async () => {
      if (!target || target.provider !== state.provider || target.sha !== state.view?.settingsSha) {
        throw new RequestRefused();
      }
      const reply = await jsonRequest(BRAINS_ROUTE + target.provider + "/disable", "POST",
        JSON.stringify({ if_settings_sha256: target.sha }));
      if (!reply || reply.v !== 2 || (reply.state !== "APPLIED" && reply.state !== "CURRENT")) {
        throw new RequestRefused();
      }
      await loadView();
      notice(reply.state === "CURRENT"
        ? "التعطيل يطابق الإعدادات الحالية؛ لم يُسجّل تغيير جديد. حُدّث العرض، ولا يُستنتج توقف العمل الجاري من هذه النتيجة."
        : "سُجّل طلب التعطيل وحُدّث العرض. لا يُستنتج توقف العمل الجاري من تسجيل الطلب.");
    }, true);
  });
  elements["disable-confirm"].addEventListener("input", () => elements["disable-confirm"].setCustomValidity(""));
  elements["provider-search"].addEventListener("input", (event) => {
    const query = event.target.value.toLocaleLowerCase();
    for (const tile of elements["provider-grid"].querySelectorAll("button")) {
      tile.hidden = !PROVIDERS[tile.dataset.provider].toLocaleLowerCase().includes(query);
    }
  });
  document.addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
      event.preventDefault();
      document.body.classList.remove("nav-collapsed");
      byId("nav-toggle").setAttribute("aria-expanded", "true");
      byId("nav-toggle").setAttribute("aria-label", "طي القائمة");
      elements["provider-search"].focus();
    }
  });
  byId("theme-toggle").addEventListener("click", (event) => {
    const dark = document.documentElement.dataset.theme !== "dark";
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    event.currentTarget.setAttribute("aria-pressed", String(dark));
    event.currentTarget.setAttribute("aria-label", dark ? "تشغيل الوضع الفاتح" : "تشغيل الوضع الداكن");
  });
  byId("nav-toggle").addEventListener("click", (event) => {
    const collapsed = document.body.classList.toggle("nav-collapsed");
    event.currentTarget.setAttribute("aria-expanded", String(!collapsed));
    event.currentTarget.setAttribute("aria-label", collapsed ? "توسيع القائمة" : "طي القائمة");
  });
  const market = {
    rows: new Map(), revision: null, selected: null, detail: null,
    generation: 0, page: 0, stream: null, request: null, detailGeneration: 0,
    dropped: null, rejected: null, reloading: null, reloadAgain: false, age: null, ageAt: null,
  };
  const trade = Object.fromEntries([
    "connection", "notice", "symbol", "family", "last", "change", "mark", "funding", "interest",
    "range", "volume", "quality", "age", "market-rows", "page", "list-state", "prev", "next",
    "search", "filter", "refresh", "chart-state", "chart-line", "chart-from", "chart-to",
    "book-state", "book-unit", "asks", "bids", "spread", "selection", "print-rows",
  ].map((id) => [id, byId("trade-" + id)]));
  const MARKET_ROWS = 100;
  const SYMBOL = /^[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}$/;
  const DECIMAL = /^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?$/;
  const FAMILIES = {
    CRYPTO_PERPETUAL: "دائمة · أصول رقمية", TRADIFI_PERPETUAL: "دائمة · TradFi",
    UNKNOWN: "غير مصنف",
  };

  function exactMarketJson(text) {
    return JSON.parse(text, (_key, value, context) => {
      if (typeof value === "number" && !Number.isSafeInteger(value)) {
        // Without source-token support, an unsafe counter is explicitly unknown.
        return context?.source && /^-?[0-9]+$/.test(context.source) ? BigInt(context.source) : null;
      }
      return value;
    });
  }
  function natural(value) {
    if (typeof value === "bigint") return value >= 0n ? value : null;
    return Number.isSafeInteger(value) && value >= 0 ? BigInt(value) : null;
  }
  function decimal(value) { return typeof value === "string" && DECIMAL.test(value) ? value : "—"; }
  function timeText(value) {
    const number = natural(value);
    if (number === null || number > 8640000000000000n) return "غير متاح";
    return new Intl.DateTimeFormat("ar-SA", { hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23", timeZone: "UTC" }).format(new Date(Number(number)));
  }
  function changed(element, value, suffix = "") {
    const text = decimal(value);
    element.textContent = text === "—" ? text : text + suffix;
    element.classList.toggle("trade-negative", text.startsWith("-"));
    element.classList.toggle("trade-positive", text !== "—" && !text.startsWith("-") && !/^0(?:\.0+)?$/.test(text));
  }
  function emptyRow(columns, message) {
    const row = node("tr", "");
    const cell = node("td", message);
    cell.colSpan = columns;
    row.append(cell);
    return row;
  }
  function stopMarketStream() { market.stream?.abort(); market.stream = null; }
  function clearMarketDetail(message = "لم تُقرأ تفاصيل العقد.") {
    market.detail = null;
    market.age = market.ageAt = null;
    for (const key of ["last", "change", "mark", "funding", "interest", "spread"]) {
      trade[key].textContent = "—";
      trade[key].classList.remove("trade-positive", "trade-negative");
    }
    trade.range.textContent = "أعلى / أدنى 24 ساعة: غير متاح";
    trade.volume.textContent = "حجم 24 ساعة: غير متاح";
    trade.quality.textContent = "حالة المصدر عند آخر قياس: غير متاحة";
    trade.age.textContent = "عمر البيانات: غير متاح";
    trade.selection.textContent = message;
    trade["book-state"].textContent = "غير متاح";
    trade.bids.replaceChildren(node("p", "لا توجد عروض شراء مقروءة.", "muted small"));
    trade.asks.replaceChildren(node("p", "لا توجد عروض بيع مقروءة.", "muted small"));
    trade["print-rows"].replaceChildren(emptyRow(4, "لا يوجد سجل تنفيذات مقروء."));
    trade["chart-line"].setAttribute("d", "");
    trade["chart-state"].textContent = "لا توجد شموع مقروءة.";
    trade["chart-from"].textContent = trade["chart-to"].textContent = "—";
  }
  function marketUnavailable(error) {
    market.generation += 1; market.detailGeneration += 1;
    market.request?.abort(); market.request = null;
    market.reloadAgain = false;
    stopMarketStream();
    market.rows.clear();
    market.revision = null;
    clearMarketDetail("البيانات غير متاحة");
    renderMarkets();
    trade.connection.textContent = "التحديث متوقف";
    trade.refresh.disabled = false;
    trade.notice.textContent = error?.status === 403
      ? "يلزم إقران صالح لهذا الجهاز لقراءة السوق."
      : "تعذّر تأكيد بيانات السوق. أعد التحديث لقراءة المصدر من جديد.";
  }
  let marketPaint = null;
  function renderMarkets() {
    if (marketPaint !== null) return;
    marketPaint = window.requestAnimationFrame(() => { marketPaint = null; paintMarkets(); });
  }
  function paintMarkets() {
    const query = trade.search.value.trim().toUpperCase();
    const group = trade.filter.value;
    const rows = [...market.rows.values()].filter((row) => row.record.symbol.toUpperCase().includes(query)
      && (!group || row.verdict.family === group))
      .sort((a, b) => a.record.symbol.localeCompare(b.record.symbol, "en"));
    const pages = Math.max(1, Math.ceil(rows.length / MARKET_ROWS));
    market.page = Math.min(market.page, pages - 1);
    const shown = rows.slice(market.page * MARKET_ROWS, (market.page + 1) * MARKET_ROWS);
    trade["market-rows"].replaceChildren(...shown.map((row) => {
      const line = node("tr", "", row.record.symbol === market.selected ? "selected" : "");
      const name = node("td", "");
      const choose = node("button", row.record.symbol, "symbol-pick");
      choose.type = "button"; choose.dir = "ltr";
      choose.addEventListener("click", () => selectMarket(row.record.symbol));
      name.append(choose);
      const last = node("td", decimal(row.ticker24h?.ticker?.last_price)); last.dir = "ltr";
      const change = node("td", ""); change.dir = "ltr";
      changed(change, row.ticker24h?.ticker?.price_change_percent, "%");
      line.append(name, last, change); return line;
    }));
    if (!shown.length) trade["market-rows"].append(emptyRow(3, "لا توجد عقود مقروءة تطابق البحث."));
    trade.page.textContent = rows.length ? `${market.page + 1} / ${pages}` : "—";
    trade.prev.disabled = market.page === 0;
    trade.next.disabled = market.page + 1 >= pages;
    trade["list-state"].textContent = market.rows.size
      ? `${market.rows.size} عقد من المصدر · ${rows.length} يطابق التصفية`
      : "لم تُقرأ قائمة عقود قابلة للتداول.";
  }
  function renderLevels(target, levels, side) {
    target.replaceChildren(...levels.map((level) => {
      const row = node("div", "", "trade-level " + side);
      row.append(node("span", decimal(level[0])), node("span", decimal(level[1])));
      return row;
    }));
    if (!levels.length) target.append(node("p", "لا توجد مستويات مقروءة.", "muted small"));
  }
  function renderChart(detail) {
    const bars = [...detail.closed_candles, ...(detail.forming_candle ? [detail.forming_candle] : [])];
    const samples = bars.map((bar) => ({ bar, value: Number(decimal(bar.close)), time: natural(bar.open_time_ms) }))
      .filter((entry) => Number.isFinite(entry.value) && entry.time !== null);
    if (!samples.length) {
      trade["chart-line"].setAttribute("d", "");
      trade["chart-state"].textContent = "لا توجد شموع مقروءة."; return;
    }
    const prices = samples.map((entry) => entry.value), low = Math.min(...prices), high = Math.max(...prices);
    const span = high - low;
    const start = samples[0].time, end = samples.at(-1).time;
    let previous = null;
    const path = samples.map((entry) => {
      const x = end === start ? 400 : 20 + 760 * Number(entry.time - start) / Number(end - start);
      const y = span === 0 ? 130 : 240 - 220 * (entry.value - low) / span;
      const command = previous === null || entry.time - previous > 60000n ? "M" : "L";
      previous = entry.time;
      return `${command}${x.toFixed(2)} ${y.toFixed(2)}`;
    }).join(" ");
    trade["chart-line"].setAttribute("d", path);
    trade["chart-state"].textContent = `${detail.closed_candles.length} شمعة مغلقة${detail.forming_candle ? " · شمعة قيد التشكّل" : ""}`;
    trade["chart-from"].textContent = timeText(samples[0].bar.open_time_ms) + " UTC";
    trade["chart-to"].textContent = timeText(samples.at(-1).bar.open_time_ms) + " UTC";
  }
  function renderDetail(detail) {
    if (!detail || detail.record?.symbol !== market.selected || !Array.isArray(detail.closed_candles)
      || detail.closed_candles.length > 120 || !Array.isArray(detail.recent_trades) || detail.recent_trades.length > 50
      || !["SELECTED", "CAPACITY", "NOT_SELECTED"].includes(detail.selection)) throw new RequestRefused();
    market.detail = detail;
    const ticker = detail.ticker24h?.ticker;
    trade.symbol.textContent = detail.record.symbol;
    trade.family.textContent = FAMILIES[detail.verdict.family] ?? "غير مصنف";
    trade.last.textContent = decimal(ticker?.last_price);
    changed(trade.change, ticker?.price_change_percent, "%");
    const mark = detail.snapshot?.mark;
    trade.mark.textContent = `${decimal(mark?.mark)} / ${decimal(mark?.index)}`;
    const next = natural(mark?.next_funding_ms), at = natural(mark?.event_ms);
    trade.funding.textContent = `${decimal(mark?.funding_rate)} / ${next !== null && at !== null && next >= at ? String((next-at)/1000n) + "s" : "—"}`;
    trade.interest.textContent = detail.open_interest ? `${decimal(detail.open_interest.interest.quantity)} ${detail.record.base_asset}` : "—";
    trade.range.textContent = `أعلى / أدنى 24 ساعة: ${decimal(ticker?.high_price)} / ${decimal(ticker?.low_price)}`;
    const volumeUnit = ticker?.volume_unit === "CONTRACT_BASE" ? "عقد" : detail.record.base_asset;
    trade.volume.textContent = `حجم 24 ساعة: ${decimal(ticker?.volume)} ${volumeUnit}`;
    trade.quality.textContent = `حالة المصدر عند آخر قياس: ${text(detail.verdict?.state)}`;
    const asOf = natural(detail.as_of_mono_ns), received = natural(detail.ticker24h?.received_mono_ns);
    market.age = asOf !== null && received !== null && asOf >= received ? (asOf-received)/1000000n : null;
    market.ageAt = performance.now();
    updateMarketAge();
    trade.selection.textContent = { SELECTED:"اشتراك التفاصيل قائم", CAPACITY:"سعة التفاصيل مشغولة؛ بياناتها غير متاحة", NOT_SELECTED:"لم يبدأ اشتراك التفاصيل" }[detail.selection];
    trade["book-state"].textContent = detail.book ? text(detail.book.state) : "غير متاح";
    trade["book-unit"].textContent = `السعر / الكمية (${unit})`;
    renderLevels(trade.asks, detail.book?.asks ?? [], "ask");
    renderLevels(trade.bids, detail.book?.bids ?? [], "bid");
    trade.spread.textContent = `${decimal(detail.snapshot?.top?.bid)} / ${decimal(detail.snapshot?.top?.ask)}`;
    trade["print-rows"].replaceChildren(...[...detail.recent_trades].reverse().map((observed) => {
      const print = observed.trade, row = node("tr", "");
      const price = node("td", decimal(print.price), print.buyer_maker ? "trade-negative" : "trade-positive");
      price.dir = "ltr";
      const quantity = node("td", decimal(print.quantity)); quantity.dir = "ltr";
      row.append(price, quantity, node("td", print.buyer_maker ? "بيع" : "شراء"), node("td", timeText(print.trade_ms)));
      return row;
    }));
    if (!detail.recent_trades.length) trade["print-rows"].append(emptyRow(4, "لا يوجد سجل تنفيذات مقروء."));
    renderChart(detail);
    const row = market.rows.get(detail.record.symbol);
    if (row) { row.ticker24h = detail.ticker24h; row.snapshot = detail.snapshot; row.verdict = detail.verdict; }
    renderMarkets();
  }
  function updateMarketAge() {
    trade.age.textContent = market.age === null ? "عمر بيانات 24 ساعة: غير متاح"
      : `عمر بيانات 24 ساعة: ${String(market.age + BigInt(Math.max(0, Math.floor(performance.now()-market.ageAt))))} ms`;
  }
  async function readUniverse(generation) {
    let after = null, revision = null;
    const rows = new Map();
    do {
      const query = new URLSearchParams({ limit: "64" });
      if (after !== null) { query.set("after", after); query.set("revision", String(revision)); }
      const value = await jsonRequest("/api/v1/market/symbols?" + query, "GET", null, market.request?.signal, true);
      if (generation !== market.generation) return false;
      const page = value?.page;
      if (value?.v !== 1 || value.verb !== "trade.universe" || !page || !Array.isArray(page.rows)
        || page.rows.length > 64 || natural(page.revision) === null || (revision !== null && natural(page.revision) !== revision)) throw new RequestRefused();
      revision = natural(page.revision);
      let last = after;
      for (const row of page.rows) {
        const symbol = row.record?.symbol;
        if (typeof symbol !== "string" || !SYMBOL.test(symbol) || (last !== null && symbol <= last)
          || row.snapshot?.record?.symbol !== symbol || row.verdict?.symbol !== symbol) throw new RequestRefused();
        rows.set(symbol, row); last = symbol;
      }
      if (page.next_after !== null && (page.next_after !== last || page.next_after === after)) throw new RequestRefused();
      after = page.next_after;
    } while (after !== null);
    if (generation !== market.generation) return false;
    market.rows = rows; market.revision = revision; renderMarkets();
    return true;
  }
  async function loadUniverse(generation) {
    try { return await readUniverse(generation); }
    catch (error) {
      if (!(error instanceof PageRevisionChanged) || generation !== market.generation) throw error;
      // Only an actual listing revision change permits one complete restart.
      return await readUniverse(generation);
    }
  }
  function reloadUniverse() {
    if (market.reloading) { market.reloadAgain = true; return; }
    const generation = market.generation;
    const pending = (async () => {
      do {
        market.reloadAgain = false;
        if (!await loadUniverse(generation)) return;
      } while (market.reloadAgain && generation === market.generation);
    })();
    market.reloading = pending;
    pending.catch((error) => { if (generation === market.generation) marketUnavailable(error); })
      .finally(() => { if (market.reloading === pending) market.reloading = null; });
  }
  function streamLoss(value) {
    const dropped = natural(value.dropped), rejected = natural(value.rejected);
    if (dropped === null || rejected === null) throw new RequestRefused();
    if ((market.dropped !== null && dropped > market.dropped) || (market.rejected !== null && rejected > market.rejected)) reloadUniverse();
    market.dropped = dropped; market.rejected = rejected;
  }
  function marketEvent(kind, value) {
    if (kind === "trade.detail") {
      if (value?.v !== 1 || value.verb !== "trade.detail" || value.symbol !== market.selected) throw new RequestRefused();
      if (value.detail === null) { clearMarketDetail("العقد غير متاح حاليًا"); const row=market.rows.get(value.symbol); if(row)row.ticker24h=null; renderMarkets(); }
      else renderDetail(value.detail);
    } else if (kind === "trade.ticker") {
      if (value?.v !== 1 || !SYMBOL.test(value.symbol) || value.kind !== "TICKER24H") throw new RequestRefused();
      streamLoss(value);
      const row = market.rows.get(value.symbol);
      if (row) row.ticker24h = value.ticker24h;
      else reloadUniverse();
      renderMarkets();
    } else if (kind === "market") {
      if (value?.v !== 1 || value.verb !== "market.update") throw new RequestRefused();
      streamLoss(value);
      if (["UNIVERSE", "INVALIDATED"].includes(value.kind)) reloadUniverse();
    } else throw new RequestRefused();
  }
  async function marketStream(symbol, generation, selection, controller) {
    const response = await fetch("/api/v1/market/stream?" + new URLSearchParams({ symbols: symbol }), {
      credentials:"same-origin", cache:"no-store", redirect:"error", signal:controller.signal,
      headers:{ Accept:"text/event-stream" },
    });
    if (!response.ok) throw new RequestRefused(response.status);
    if (response.headers.get("content-type")?.split(";", 1)[0].trim() !== "text/event-stream" || !response.body) throw new RequestRefused();
    const reader = response.body.getReader(), decoder = new TextDecoder("utf-8", { fatal:true });
    let buffer = "";
    trade.connection.textContent = "قناة السوق متصلة";
    try {
      while (true) {
        const part = await reader.read();
        if (part.done) throw new RequestRefused();
        if (generation !== market.generation || selection !== market.detailGeneration) return;
        buffer += decoder.decode(part.value, { stream:true });
        let end;
        while ((end = buffer.indexOf("\n\n")) >= 0) {
          const frame = buffer.slice(0, end); buffer = buffer.slice(end+2);
          if (frame.length > SSE_FRAME_BYTES) throw new RequestRefused();
          const lines = frame.split("\n");
          if (lines.length !== 2 || !lines[0].startsWith("event: ") || !lines[1].startsWith("data: ")) throw new RequestRefused();
          const payload = lines[1].slice(6);
          if (new TextEncoder().encode(payload).byteLength > FRAME_BYTES) throw new RequestRefused();
          marketEvent(lines[0].slice(7), exactMarketJson(payload));
        }
        if (buffer.length > SSE_FRAME_BYTES) throw new RequestRefused();
      }
    } finally {
      try { await reader.cancel(); } catch { /* The original disconnect already ended this reader. */ }
      reader.releaseLock();
    }
  }
  function selectMarket(symbol) {
    if (!market.rows.has(symbol)) return;
    stopMarketStream(); market.detailGeneration += 1;
    market.selected = symbol; market.dropped = market.rejected = null;
    clearMarketDetail("بانتظار التفاصيل"); trade.symbol.textContent = symbol;
    trade.family.textContent = FAMILIES[market.rows.get(symbol).verdict.family] ?? "غير مصنف";
    renderMarkets();
    const controller = market.stream = new AbortController();
    const generation = market.generation, selection = market.detailGeneration;
    marketStream(symbol, generation, selection, controller).catch((error) => {
      if (!controller.signal.aborted && generation === market.generation && selection === market.detailGeneration) marketUnavailable(error);
    });
  }
  async function refreshMarket() {
    stopMarketStream(); market.generation += 1; market.detailGeneration += 1;
    market.request?.abort(); market.request = new AbortController();
    market.reloading = null; market.reloadAgain = false;
    const generation = market.generation;
    trade.refresh.disabled = true; trade.notice.textContent = "تُقرأ قائمة العقود وبياناتها الآن…";
    clearMarketDetail("بانتظار المصدر"); market.rows.clear(); renderMarkets();
    try {
      if (!await loadUniverse(generation)) return;
      const selected = market.rows.has(market.selected) ? market.selected : market.rows.keys().next().value;
      trade.notice.textContent = "عرض قرائي. البيانات غير المتاحة تبقى واضحة، ولا يُرسل أي أمر.";
      if (selected) selectMarket(selected); else trade.connection.textContent = "لا توجد عقود مقروءة";
    } catch (error) { if (generation === market.generation) marketUnavailable(error); }
    finally { if (generation === market.generation) trade.refresh.disabled = false; }
  }
  trade.refresh.addEventListener("click", refreshMarket);
  trade.search.addEventListener("input", () => { market.page=0; renderMarkets(); });
  trade.filter.addEventListener("change", () => { market.page=0; renderMarkets(); });
  trade.prev.addEventListener("click", () => { market.page=Math.max(0,market.page-1); renderMarkets(); });
  trade.next.addEventListener("click", () => { market.page+=1; renderMarkets(); });
  window.addEventListener("portal-paired", refreshMarket);
  const marketAgeTimer = window.setInterval(updateMarketAge, 1000);
  window.addEventListener("pagehide", () => {
    stopMarketStream(); market.generation+=1; market.detailGeneration+=1;
    market.request?.abort(); market.request=null;
    market.rows.clear(); market.selected=null; clearMarketDetail(); window.clearInterval(marketAgeTimer);
  });
  refreshMarket();

  window.addEventListener("pagehide", () => {
    state.controller?.abort();
    state.csrf = null;
    state.account = "";
    elements["pair-code"].value = "";
    elements["disable-confirm"].value = "";
    clearPrivate();
  });
  byId("greeting").textContent = new Intl.DateTimeFormat("en-US", {
    timeZone: "Asia/Riyadh", hour: "numeric", hourCycle: "h23",
  }).format(new Date()) < 12 ? "صباح الخير" : "مساء الخير";
  controls();
  elements.refresh.click();
})();
