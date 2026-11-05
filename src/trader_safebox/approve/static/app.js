/* The safe-box page's script: one confirmation per act, JSON POSTs with the CSRF token, job
   polling through view, and pairing. No framework, nothing loaded from anywhere else, no
   storage (no WebCrypto or IndexedDB keys, 4.4). sbox decides every act; this only asks. */
(function () {
  "use strict";

  var meta = document.querySelector('meta[name="csrf"]');
  var csrf = meta ? meta.getAttribute("content") || "" : "";
  var POLL_MS = 2000;

  // Arabic fix steps for sbox's refusal codes; an unknown code is shown as it is.
  var FIX = {
    DEVICE: "هذا الجهاز غير مقترن أو انتهى اقترانه. اقترن من جديد.",
    CSRF: "انتهت صلاحية الصفحة. أعد تحميلها ثم حاول مرة أخرى.",
    ORIGIN: "رُفض الطلب لأنه لم يأتِ من هذه الصفحة.",
    STALE: "تغيّرت أرقامك منذ فتحت الصفحة. أعد تحميلها.",
    CEILINGS: "القيم غير مقبولة. راجع الأرقام.",
    RECIPIENT: "العنوان غير مقبول.",
    APPROVAL: "الطلب لم يعد قابلاً للقرار (انتهى أو قُرر أو تغيّر محتواه).",
    KEY_NOT_CHECKED: "افحص المفتاح فحصاً كاملاً قبل التفعيل.",
    KEY_SWAP: "لم يتم التبديل. المفتاح القديم ما زال يعمل.",
    PERMISSION: "صلاحية السحب أو التحويل مفعلة في المنصة. أطفئها في إعدادات المفتاح ثم افحص من جديد.",
    IP: "عنوان الخروج غير مسموح في إعدادات المفتاح بالمنصة. أضف العنوان المذكور في الفحص.",
    NOT_FLAT: "لا يمكن الفصل وهناك مركز أو أمر مفتوح.",
    CAP: "طلبات الاقتران المعلقة كثيرة. انتظر عشر دقائق.",
    RATE: "طلبات اقتران كثيرة من هذا العنوان خلال ساعة. انتظر.",
    SBOX: "الصندوق الآمن لم يجب. حاول مرة أخرى بعد لحظة."
  };

  function say(text, bad) {
    var box = document.getElementById("status") || document.getElementById("pair-state");
    if (!box) { return; }
    box.hidden = false;
    box.textContent = text;
    box.className = box.id === "status" ? (bad ? "status bad" : "status") : "";
  }

  function explain(body) {
    var code = String(body.refused || "");
    return FIX[code] || ("رُفض: " + code + (body.reason ? " (" + body.reason + ")" : ""));
  }

  function send(path, args, token) {
    var headers = { "Content-Type": "application/json" };
    if (token) { headers["X-CSRF-Token"] = token; }
    return fetch(path, {
      method: "POST", credentials: "same-origin", headers: headers,
      body: JSON.stringify({ args: args })
    }).then(function (reply) {
      return reply.json().then(function (body) { return { status: reply.status, body: body }; });
    });
  }

  function poll(section, venue) {
    var path = "/view/" + section + (venue ? "?v=" + encodeURIComponent(venue) : "");
    var timer = setInterval(function () {
      fetch(path, { credentials: "same-origin" }).then(function (reply) {
        if (reply.status === 401) { location.href = "/pair"; return null; }
        return reply.json();
      }).then(function (body) {
        if (!body) { return; }
        var done = section === "golive_package" ? body.state === "READY" : !body.job || body.job === "DONE" || body.job === "FAILED";
        if (done) { clearInterval(timer); location.reload(); }
      });
    }, POLL_MS);
  }

  function act(verb, args, el) {
    say("جارٍ الإرسال...", false);
    return send("/act/" + verb, args, csrf).then(function (res) {
      if (res.status === 401) { location.href = "/pair"; return; }
      if (res.body.refused) { say(explain(res.body), true); return; }
      if (el && el.dataset.show && res.body[el.dataset.show]) {
        var out = document.createElement("p");
        out.className = "pubkey";
        out.textContent = "المفتاح العام (ضعه في المنصة): " + res.body[el.dataset.show];
        el.insertAdjacentElement("afterend", out);
        say("تم. انسخ المفتاح العام إلى المنصة.", false);
        return;
      }
      if (el && el.dataset.job) { say("بدأ الفحص. تتحدث الصفحة عند انتهائه.", false); poll(el.dataset.job, args.v); return; }
      say("تم.", false);
      setTimeout(function () { location.reload(); }, 800);
    }, function () { say(FIX.SBOX, true); });
  }

  function confirmTyped(el, args) {
    var typed = window.prompt(el.dataset.confirm || "");
    if (typed !== el.dataset.typed) { say("ما كتبته لا يطابق، لم يُرسل شيء.", true); return false; }
    args.typed = typed;
    return true;
  }

  document.addEventListener("click", function (ev) {
    var el = ev.target.closest("button.act");
    if (el) {
      var args = JSON.parse(el.dataset.args || "{}");
      if (el.dataset.typed) {
        if (!confirmTyped(el, args)) { return; }
      } else if (!window.confirm(el.dataset.confirm || "تؤكد؟")) {
        return;
      }
      act(el.dataset.verb, args, el);
      return;
    }
    var gap = ev.target.closest("button.gap-switch");
    if (gap) {
      var field = document.querySelector('input[data-num="guard.gap_budget"]');
      if (!field) { say("مفتاح الفجوة غير موجود في أرقامك.", true); return; }
      field.value = gap.dataset.on === "true" ? "false" : "true";
      saveNumbers(document.querySelector("form.numbers"));
    }
  });

  function valueOf(input) {
    var type = input.dataset.type;
    if (type === "int") {
      if (!/^-?[0-9]+$/.test(input.value.trim())) { throw new Error(input.dataset.num); }
      return parseInt(input.value.trim(), 10);
    }
    if (type === "bool") {
      if (input.value !== "true" && input.value !== "false") { throw new Error(input.dataset.num); }
      return input.value === "true";
    }
    return input.value.trim();
  }

  function saveNumbers(form) {
    var numbers = {};
    var changes = [];
    var inputs = form.querySelectorAll("input[data-num]");
    try {
      inputs.forEach(function (input) {
        var path = input.dataset.num.split(".");
        var node = numbers;
        for (var i = 0; i < path.length - 1; i += 1) {
          node[path[i]] = node[path[i]] || {};
          node = node[path[i]];
        }
        node[path[path.length - 1]] = valueOf(input);
        if (String(input.value).trim() !== input.dataset.old) {
          changes.push(input.dataset.num + ": " + input.dataset.old + " ← " + input.value.trim());
        }
      });
    } catch (bad) {
      say("قيمة غير صالحة: " + bad.message, true);
      return;
    }
    if (!changes.length) { say("لا تغيير.", false); return; }
    if (!window.confirm("القديم والجديد:\n" + changes.join("\n") + "\nتحفظ؟ يطبق فوراً ويصلك إيصال.")) { return; }
    act("ceilings.save", { numbers: numbers, version: parseInt(form.dataset.version, 10) });
  }

  document.addEventListener("submit", function (ev) {
    var form = ev.target;
    ev.preventDefault();
    if (form.classList.contains("numbers")) { saveNumbers(form); return; }
    if (form.classList.contains("recipient")) {
      var to = form.elements.recipient.value.trim();
      if (to && window.confirm("تغيّر بريد الاستلام إلى " + to + "؟ يصل بريد تجربة للعنوان الجديد.")) {
        act("mail.recipient.save", { recipient: to });
      }
      return;
    }
    if (form.classList.contains("key-submit")) {
      var key = { v: form.dataset.v, api_key: form.elements.api_key.value.trim() };
      if (form.elements.secret.value) { key.secret = form.elements.secret.value; }
      if (form.elements.passphrase.value) { key.passphrase = form.elements.passphrase.value; }
      form.reset();
      if (key.api_key && window.confirm("ترسل المفتاح مختوماً إلى الصندوق الآمن؟")) { act("key.submit", key); }
      return;
    }
    if (form.classList.contains("manual")) {
      var venues = Array.prototype.map.call(form.querySelectorAll('input[name="venue"]:checked'), function (box) { return box.value; });
      var symbols = form.elements.symbols.value.split(",").map(function (s) { return s.trim().toUpperCase(); }).filter(Boolean);
      if (!venues.length || !symbols.length || symbols.length > 5) { say("اختر منصة ورمزاً واحداً على الأقل، وحتى 5 رموز.", true); return; }
      if (window.confirm("جلسة يدوية 60 دقيقة على " + venues.join("، ") + " للرموز " + symbols.join("، ") + "؟")) {
        act("manual.open", { venues: venues, symbols: symbols });
      }
      return;
    }
    if (form.classList.contains("nonparent")) {
      var release = form.elements.release_id.value.trim();
      if (!release) { return; }
      var typed = window.prompt("اكتب رقم النسخة مرة أخرى لتفعّلها: " + release);
      if (typed !== release) { say("ما كتبته لا يطابق، لم يُرسل شيء.", true); return; }
      act("release.activate_nonparent", { release_id: release, typed: typed });
    }
  });

  document.querySelectorAll("[data-poll]").forEach(function (el) { poll(el.dataset.poll, el.dataset.v); });

  // Pairing (the /pair page only).
  var startButton = document.getElementById("pair-start");
  function watchPairing(token) {
    var timer = setInterval(function () {
      fetch("/pair/status", { credentials: "same-origin" }).then(function (reply) { return reply.json(); }).then(function (body) {
        var state = document.getElementById("pair-state");
        if (body.display_id) {
          document.getElementById("pair-box").hidden = false;
          document.getElementById("pair-code").textContent = body.display_id;
        }
        if (body.state === "APPROVED") {
          clearInterval(timer);
          send("/pair/finish", {}, token).then(function (res) {
            if (res.status === 200) { location.href = "/"; } else { state.textContent = explain(res.body); }
          });
        } else if (body.state === "PENDING") {
          state.textContent = "بانتظار موافقتك عند الراوتر...";
        } else {
          clearInterval(timer);
          state.textContent = body.state === "REJECTED" ? "رُفض الطلب." : "انتهت مهلة الطلب. ابدأ من جديد.";
          startButton.disabled = false;
        }
      });
    }, POLL_MS);
  }
  if (startButton) {
    if (csrf) { startButton.disabled = true; watchPairing(csrf); }
    startButton.addEventListener("click", function () {
      startButton.disabled = true;
      send("/pair/start", {}, "").then(function (res) {
        if (res.status !== 200) { say(explain(res.body), true); startButton.disabled = false; return; }
        document.getElementById("pair-box").hidden = false;
        document.getElementById("pair-code").textContent = res.body.display_id;
        watchPairing(res.body.csrf);
      }, function () { say(FIX.SBOX, true); startButton.disabled = false; });
    });
  }
}());
