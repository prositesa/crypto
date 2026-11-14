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
  const SHA256 = /^[a-f0-9]{64}$/;
  const ACCOUNT_ID = /^acc_[0-9A-HJKMNP-TV-Z]{26}$/;
  const CSRF = /^[A-Za-z0-9_-]{43}$/;
  const FRAME_BYTES = 256 * 1024;
  const PAGE_ROWS = 128;
  const state = {
    provider: "codex_cli", account: "", view: null, csrf: null,
    busy: false, controller: null, disableTarget: null,
  };
  const byId = (id) => document.getElementById(id);
  const elements = Object.fromEntries([
    "provider-select", "account-select", "provider-search", "provider-grid", "refresh",
    "notice", "account-count", "account-count-note", "active-account", "view-time",
    "models", "account-list", "account-page", "signin-state", "next-page", "disable-open",
    "write-help", "device-state", "pair-form", "pair-code", "pair-submit", "disable-dialog",
    "disable-form", "disable-provider", "disable-confirm", "disable-cancel", "disable-submit",
  ].map((id) => [id, byId(id)]));

  class RequestRefused extends Error {
    constructor(status = 0) {
      super("PORTAL_REQUEST_UNCONFIRMED");
      this.status = status;
    }
  }

  function sha256(value) {
    return typeof value === "string" && SHA256.test(value);
  }

  function accountId(value) {
    return typeof value === "string" && ACCOUNT_ID.test(value);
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
    elements["provider-grid"].setAttribute("aria-busy", String(busy));
    for (const id of ["provider-select", "refresh", "pair-submit", "pair-code", "disable-submit"]) {
      elements[id].disabled = busy;
    }
    for (const tile of elements["provider-grid"].querySelectorAll("button")) tile.disabled = busy;
    elements["account-select"].disabled = busy || !state.view;
    elements["next-page"].disabled = busy || !state.view?.nextAfter || Boolean(state.account);
    elements["disable-open"].disabled = busy || !state.view || !state.csrf;
    elements["write-help"].textContent = state.csrf
      ? "طلب التعطيل يتطلب تأكيدك ويستخدم العرض المقروء حاليًا."
      : "القراءة متاحة للجهاز المقترن. لإجراء تغييرات، أقرنه في الصفحة الحالية.";
  }

  function clearPrivate() {
    state.view = null;
    state.disableTarget = null;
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

  async function jsonRequest(path, method = "GET", body = null) {
    const headers = { Accept: "application/json" };
    if (method === "POST") headers["Content-Type"] = "application/json";
    if (method === "POST" && path !== PAIR_ROUTE) {
      if (!state.csrf) throw new RequestRefused(403);
      headers["X-Trader-CSRF"] = state.csrf;
    }
    const response = await fetch(path, {
      method, headers, body, credentials: "same-origin", cache: "no-store",
      redirect: "error", signal: state.controller.signal,
    });
    if (!response.ok) throw new RequestRefused(response.status);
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
      reader.releaseLock();
    }
    const bytes = new Uint8Array(length);
    let offset = 0;
    for (const chunk of chunks) {
      bytes.set(chunk, offset);
      offset += chunk.byteLength;
    }
    return JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes));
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
    // Retain only fields this read-only display consumes. Challenge material is not retained.
    return {
      accounts: value.accounts, total: value.total_accounts, models: value.models,
      active: value.active?.account_id ?? null, settingsSha: value.settings.sha256,
      journalTip: value.journal_tip, nextAfter: value.next_after_account_id,
      asOf: value.as_of_utc_ns, signinState: value.signin?.state ?? null,
    };
  }

  function count(value) {
    return Number.isSafeInteger(value) && value >= 0
      ? new Intl.NumberFormat("en-US").format(value) : "غير متاح";
  }

  function timeLabel(value) {
    if (typeof value !== "number" || !Number.isFinite(value) || value < 0) return "وقت العرض غير متاح";
    const date = new Date(Math.trunc(value / 1000000));
    if (!Number.isFinite(date.getTime())) return "وقت العرض غير متاح";
    return "وقت العرض: " + new Intl.DateTimeFormat("ar-SA-u-nu-latn", {
      timeZone: "Asia/Riyadh", hour: "2-digit", minute: "2-digit", day: "numeric", month: "short",
    }).format(date);
  }

  function render(view) {
    elements["account-count"].textContent = count(view.total);
    elements["account-count-note"].textContent = "من عرض المزوّد المحدد";
    elements["active-account"].textContent = view.active ? "يوجد حساب مفعّل" : "لا يوجد";
    elements["view-time"].textContent = timeLabel(view.asOf);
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
      details.append(node("span", "حالة الشروط: " + text(account.terms.status)));
      details.append(node("span", account.account_id === view.active ? "الحساب المفعّل" : "حساب مسجّل"));
      if (account.removed_utc_ns !== null) details.append(node("span", "أُزيل الحساب"));
      details.append(node("span", "آخر سجل: " + (account.last_state ? text(account.last_state.display) : "لا يوجد")));
      row.append(heading, details, node("p", "الهوية الحالية غير معلومة؛ آخر سجل لا يثبت الجاهزية.", "muted small"));
      return row;
    });
    elements["account-select"].replaceChildren(...options);
    elements["account-select"].value = state.account;
    elements["account-list"].replaceChildren(...(accounts.length ? accounts
      : [node("p", "لا توجد حسابات في الصفحة المقروءة.", "empty-copy")]));
    elements["account-page"].textContent = "الحسابات المعروضة: " + count(view.accounts.length)
      + " · الإجمالي: " + count(view.total) + (view.nextAfter ? " · توجد صفحة تالية" : "");
    for (const tile of elements["provider-grid"].querySelectorAll("button")) {
      tile.querySelector(".provider-caption").textContent = tile.dataset.provider === state.provider
        ? "قُرئ العرض · الجاهزية غير متحققة" : "لم يُقرأ الآن";
    }
    elements["device-state"].textContent = "قُبلت قراءة الجهاز الحالية";
    controls();
  }

  async function loadView(next = false) {
    const query = new URLSearchParams();
    if (state.account) query.set("account_id", state.account);
    if (next) {
      if (!state.view?.nextAfter || state.account) throw new RequestRefused();
      query.set("after_account_id", state.view.nextAfter);
      query.set("expected_journal_tip", state.view.journalTip);
    }
    const suffix = query.size ? "?" + query.toString() : "";
    const value = await jsonRequest(BRAINS_ROUTE + state.provider + suffix);
    state.view = privateView(value);
    render(state.view);
  }

  async function perform(action, mutation = false) {
    if (state.busy) return;
    state.busy = true;
    state.controller = new AbortController();
    controls();
    notice("جارٍ تنفيذ الطلب…");
    try {
      await action();
    } catch (error) {
      clearPrivate();
      if (error instanceof RequestRefused && (error.status === 401 || error.status === 403)) {
        state.csrf = null;
        elements["device-state"].textContent = "يلزم التحقق من الجهاز";
        notice("تعذّر قبول الطلب. تحقّق من إقران هذا الجهاز وصلاحية وصوله.", true);
      } else if (mutation) {
        notice("لم تتأكد نتيجة الطلب. حدّث العرض قبل محاولة جديدة يدويًا.", true);
      } else {
        notice("البيانات غير متاحة الآن. لا توجد نتيجة بديلة محفوظة؛ يمكنك التحديث يدويًا.", true);
      }
    } finally {
      state.controller.abort();
      state.controller = null;
      state.busy = false;
      controls();
    }
  }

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
    }, true);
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
