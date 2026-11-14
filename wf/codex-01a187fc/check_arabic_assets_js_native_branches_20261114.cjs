"use strict";
// Development-only selected-source DATA controls; no browser, fetch or native service runs.
const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const R = "C:/Users/NSDAA/CRYPTO";
const W = R + "/.claude/worktrees/p6-portal-arabic-assets";
const E = R + "/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/early-arabic-assets-author-v1/js-review-repair-v1";
const beforePath = E + "/SOURCE_JS_BEFORE.js";
const currentPath = W + "/src/trader_dash/static/app.js";
const sha = (b) => crypto.createHash("sha256").update(b).digest("hex");
const original = fs.readFileSync(beforePath, "utf8");
const current = fs.readFileSync(currentPath, "utf8");
assert.equal(sha(original), "1631765d6cfba92a3307e674af2b2e8efed27715d65dd8a3ecb124af631787d3");
const records = [];
const H1 = "a".repeat(64), H2 = "b".repeat(64), ACC = "acc_00000000000000000000000001";
function braceEnd(source, start) {
  let depth = 0, quote = null, comment = null;
  for (let i = start; i < source.length; i++) {
    const ch = source[i], next = source[i + 1];
    if (comment === "line") { if (ch === "\n") comment = null; continue; }
    if (comment === "block") { if (ch === "*" && next === "/") { comment = null; i++; } continue; }
    if (quote) { if (ch === "\\") i++; else if (ch === quote) quote = null; continue; }
    if (ch === "/" && next === "/") { comment = "line"; i++; continue; }
    if (ch === "/" && next === "*") { comment = "block"; i++; continue; }
    if (ch === '"' || ch === "'") { quote = ch; continue; }
    assert.notEqual(ch, "`", "These selected functions contain no template literals");
    if (ch === "{") depth++;
    if (ch === "}" && --depth === 0) return i;
  }
  throw new Error("source brace not closed");
}
function declaration(source, name, kind = "function") {
  const re = new RegExp("(?:async )?" + kind + " " + name + "(?:\\(|\\s)");
  const match = re.exec(source);
  if (!match) return null;
  const open = source.indexOf("{", match.index);
  return source.slice(match.index, braceEnd(source, open) + 1);
}
function constant(source, name) {
  const match = new RegExp("^  const " + name + " = (.*);$", "m").exec(source);
  return match ? "const " + name + " = " + match[1] + ";" : "";
}
function selectedContext(source, value) {
  const effects = { requests: [], renders: 0, clears: 0 };
  const state = { provider: "codex_cli", account: "", view: null };
  const context = vm.createContext({
    state, URLSearchParams,
    elements: { "provider-select": { value: "codex_cli" }, "provider-grid": { querySelectorAll: () => [] } },
    clearPrivate: () => { effects.clears++; },
    jsonRequest: async (...args) => { effects.requests.push(args); return JSON.parse(JSON.stringify(value)); },
    render: () => { effects.renders++; },
  });
  const names = ["sha256", "accountId", "privateView", "loadView", "selectProvider"];
  const pieces = [declaration(source, "RequestRefused", "class"), constant(source, "SHA256"),
    constant(source, "ACCOUNT_ID"), constant(source, "PAGE_ROWS"), constant(source, "BRAINS_ROUTE"),
    constant(source, "PROVIDERS")];
  // PROVIDERS is the original fixed multiline data object, not a caller auth/config port.
  pieces[pieces.length - 1] = 'const PROVIDERS = Object.freeze({codex_cli:"Codex"});';
  for (const name of names) { const text = declaration(source, name); if (text) pieces.push(text); }
  new vm.Script(pieces.filter(Boolean).join("\n"), { filename: "actual-selected-source-functions.js" }).runInContext(context);
  return { context, effects, state, selectedHashes: Object.fromEntries(names.map((n) => [n, declaration(source, n)]).filter((x) => x[1]).map(([n,s]) => [n,sha(s)])) };
}
function emptyView() {
  return { schema_version: 1, provider_id: "codex_cli", dispatch_capability: "UNVERIFIED",
    journal_tip: H1, settings: { generation: 1, sha256: H2, record_hash: H1, storage_revision: 2 },
    accounts_sha256: H1, accounts: [], total_accounts: 0, models: {
      forecaster: null, advisor: null, final: null, available_models: "UNKNOWN" },
    active: null, pending: null, signin: null, next_after_account_id: null, as_of_utc_ns: 1000000 };
}
function accountView() {
  const value = emptyView();
  value.accounts = [{ provider_id: "codex_cli", account_id: ACC, plan: null, added_utc_ns: 0,
    removed_utc_ns: null, terms: {register_version: 1,status:null,reason:null,source:null,checked_utc:null,warn:null,recheck_note:null},
    last_state: null, identity: {email_state:"UNKNOWN",reason:"NO_OBSERVATION",source:null,observed_utc_ns:null,email:null} }];
  value.total_accounts = 1;
  value.active = {account_id:ACC,reason:"OTHER",recorded_utc_ns:0,activation_generation:1,effective_utc_ns:0};
  value.next_after_account_id = ACC;
  return value;
}
async function observeLoad(source, value) {
  const fixture = selectedContext(source, value);
  let error = null;
  try { await new vm.Script("loadView()", { filename:"actual-loadView-call.js" }).runInContext(fixture.context); }
  catch (caught) { error = caught; }
  return { ...fixture, error, accepted: error === null };
}
function setField(value, key, replacement) {
  if (key === "journal_tip") value.journal_tip = replacement;
  if (key === "settings.sha256") value.settings.sha256 = replacement;
  if (key === "accounts.account_id") value.accounts[0].account_id = replacement;
  if (key === "active.account_id") value.active.account_id = replacement;
  if (key === "cursor") value.next_after_account_id = replacement;
}
function callbackSource(source) {
  const marker = 'elements["disable-form"].addEventListener("submit", (event) => {';
  const start = source.indexOf(marker); assert(start >= 0);
  const open = start + marker.length - 1;
  const end = braceEnd(source, open);
  assert.equal(source.slice(end + 1, end + 4), ");\n");
  return source.slice(start, end + 3);
}
async function observeDisable(source, reply, failureStage = null) {
  const effects = { requests: [], loads: 0, notices: [], closed: 0, mutations: [] };
  const primary = new Error("synthetic source-control primary");
  let registered = null, pending = null;
  const context = vm.createContext({
    state: { provider: "codex_cli", view: {settingsSha:H2}, disableTarget: {provider:"codex_cli",sha:H2} },
    elements: {
      "disable-form": { addEventListener: (type, fn) => {assert.equal(type,"submit"); registered=fn;} },
      "disable-confirm": {value:"تعطيل"},
      "disable-dialog": {close:()=>{effects.closed++;}},
    },
    jsonRequest: async (...args) => { effects.requests.push(args); if(failureStage==="send") throw primary; return reply; },
    loadView: async () => { effects.loads++; if(failureStage==="read") throw primary; },
    notice: (value) => { effects.notices.push(value); },
    perform: (action, mutation) => { effects.mutations.push(mutation); pending=action(); },
  });
  new vm.Script(declaration(source,"RequestRefused","class") + "\n" + constant(source,"BRAINS_ROUTE")
    + "\n" + callbackSource(source), {filename:"actual-selected-disable-registration.js"}).runInContext(context);
  assert.equal(typeof registered,"function");
  registered({preventDefault:()=>{}});
  let error = null; try { await pending; } catch(caught){error=caught;}
  return {effects,error,primary,callback_sha256:sha(callbackSource(source))};
}
(async () => {
  // Confirm actual prior source mechanics; these are not browser or native RED results.
  for (const key of ["journal_tip", "settings.sha256"]) {
    const value=emptyView();setField(value,key,[H1]);const old=await observeLoad(original,value);
    assert.equal(old.accepted,true);assert.equal(old.effects.renders,1);
    records.push({scope:"prior-source-isolated-DATA",case:key+" array coercion",accepted:old.accepted});
  }
  const oldNative=await observeLoad(original,accountView());assert.equal(oldNative.accepted,false);
  const oldCurrent=await observeDisable(original,{v:2,state:"CURRENT"});assert(oldCurrent.error);assert.equal(oldCurrent.effects.loads,0);
  records.push({scope:"prior-source-isolated-DATA",case:"genuine canonical acc_ ID",accepted:false});
  records.push({scope:"prior-source-isolated-DATA",case:"CURRENT success",loads:0,accepted:false});
  for (const value of [emptyView(),accountView()]) {
    const row=await observeLoad(current,value);assert.equal(row.accepted,true);assert.equal(row.effects.requests.length,1);assert.equal(row.effects.renders,1);
    assert.equal(row.state.view.settingsSha,H2);assert.equal(row.state.view.journalTip,H1);
    if(value.accounts.length){assert.equal(row.state.view.accounts[0].account_id,ACC);assert.equal(row.state.view.active,ACC);assert.equal(row.state.view.nextAfter,ACC);}
    records.push({scope:"current-source-isolated-DATA",case:value.accounts.length?"canonical native account view":"original empty native view",accepted:true,requests:1,renders:1});
  }
  for (const key of ["journal_tip","settings.sha256","accounts.account_id","active.account_id","cursor"]) {
    for (const replacement of [[key.includes("account")||key==="cursor"?ACC:H1],{},42,true,[]]) {
      const value=accountView();setField(value,key,replacement);const row=await observeLoad(current,value);
      assert.equal(row.accepted,false,key);assert.equal(row.error.constructor.name,"RequestRefused");
      assert.equal(row.effects.requests.length,1);assert.equal(row.effects.renders,0);assert.equal(row.state.view,null);
      records.push({scope:"current-source-isolated-DATA",case:key+" nonstring "+JSON.stringify(replacement),accepted:false,retained:false,renders:0});
    }
  }
  for (const key of ["accounts.account_id","active.account_id","cursor"]) {
    const value=accountView();setField(value,key,H1);const row=await observeLoad(current,value);
    assert.equal(row.accepted,false);assert.equal(row.state.view,null);records.push({scope:"current-source-isolated-DATA",case:key+" SHA is not AccountId",accepted:false});
  }
  for (const provider of [["codex_cli"],{},42,null]) {
    const row=selectedContext(current,emptyView());row.context.inputProvider=provider;
    assert.throws(()=>new vm.Script("selectProvider(inputProvider)").runInContext(row.context),/PORTAL_REQUEST_UNCONFIRMED/);
    assert.equal(row.state.provider,"codex_cli");assert.equal(row.effects.clears,0);
    records.push({scope:"current-source-isolated-DATA",case:"provider native type "+JSON.stringify(provider),accepted:false,effects:0});
  }
  for (const state of ["CURRENT","APPLIED"]) {
    const row=await observeDisable(current,{v:2,request_id:"source-control-DATA",verb:"brain.reply",state,generation:1,settings_sha256:H2,journal_hash:H1,values:[],dispatch_capability:"UNVERIFIED",storage_revision:2,settings_revision:2});
    assert.equal(row.error,null);assert.equal(row.effects.requests.length,1);assert.equal(row.effects.loads,1);assert.equal(row.effects.notices.length,1);assert.deepEqual(row.effects.mutations,[true]);
    assert.equal(row.effects.requests[0][0],"/api/v1/brains/codex_cli/disable");assert.equal(row.effects.requests[0][1],"POST");assert.equal(row.effects.requests[0][2],JSON.stringify({if_settings_sha256:H2}));
    if(state==="CURRENT") assert(row.effects.notices[0].includes("لم يُسجّل تغيير جديد"));
    else assert(row.effects.notices[0].includes("سُجّل طلب التعطيل"));
    assert(row.effects.notices[0].includes("لا يُستنتج توقف العمل الجاري"));
    records.push({scope:"current-source-isolated-DATA",case:"disable "+state,requests:1,freshLoads:1,noticeTruthful:true});
  }
  for (const reply of [{v:1,state:"APPLIED"},{v:true,state:"CURRENT"},{v:2,state:"CURRENT_EXTRA"},{v:2,state:["CURRENT"]},{v:2,state:"UNKNOWN"}]) {
    const row=await observeDisable(current,reply);assert(row.error);assert.equal(row.effects.requests.length,1);assert.equal(row.effects.loads,0);assert.equal(row.effects.notices.length,0);
    records.push({scope:"current-source-isolated-DATA",case:"disable closed response "+JSON.stringify(reply),accepted:false,freshLoads:0,successNotices:0});
  }
  for (const stage of ["send","read"]) {
    const row=await observeDisable(current,{v:2,state:"CURRENT"},stage);assert.equal(row.error,row.primary);assert.equal(row.effects.requests.length,1);assert.equal(row.effects.notices.length,0);assert.equal(row.effects.loads,stage==="read"?1:0);
    records.push({scope:"current-source-isolated-DATA",case:"original "+stage+" primary",samePrimary:true,requests:1,successNotices:0});
  }
  assert.equal(fs.readFileSync(currentPath,"utf8"),current);
  const result={at:new Date().toISOString(),status:"BOUNDED_ORIGINAL_JS_FUNCTION_BRANCH_INPUTSHAPE_DATA_CONTROLS_PASS",before_source_sha256:sha(original),current_source_sha256:sha(current),node:process.version,controls:records,control_count:records.length,selected_function_hashes:selectedContext(current,emptyView()).selectedHashes,disable_callback_sha256:sha(callbackSource(current)),limits:["Only byte-extracted original selected JS functions/callback execute in isolated Node DATA context.","HTTP/DOM/render/jsonRequest/owner auth are bounded DATA observations, never native authority or browser acceptance.","No full app/IIFE, browser, network, backend, Python product import, package, Docker, router, paid, or new dependency runs.","Prior-source behaviors are isolated mechanics, not product runtime RED receipts; no CSRF or terminal-newline defect is alleged."]};
  fs.writeFileSync(E+"/BOUNDED_JS_CONTROLS_RESULT.json",JSON.stringify(result,null,2)+"\n",{encoding:"utf8",flag:"wx"});
  process.stdout.write(JSON.stringify({status:result.status,control_count:result.control_count,before:result.before_source_sha256,current:result.current_source_sha256})+"\n");
})().catch((error)=>{process.stderr.write(error.stack+"\n");process.exitCode=1;});
