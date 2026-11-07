/* The safe-box page's script: one confirmation per act, JSON POSTs with the CSRF token, job
   polling through view, pairing, and the sealed key intake. No framework, nothing loaded from
   anywhere else, no storage: no stored WebCrypto or IndexedDB key (4.4); the sealing keys are
   ephemeral, non-extractable and live only for one seal. sbox decides every act; this only asks. */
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
    SEALED: "لم يُرسل المفتاح: يُقبل مختوماً فقط. ابدأ ربطاً مختوماً من جديد.",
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
      if (res.status === 401) { location.href = "/pair"; return false; }
      if (res.body.refused) { say(explain(res.body), true); return false; }
      if (el && el.dataset.show && res.body[el.dataset.show]) {
        var out = document.createElement("p");
        out.className = "pubkey";
        out.textContent = "المفتاح العام (ضعه في المنصة): " + res.body[el.dataset.show];
        el.insertAdjacentElement("afterend", out);
        say("تم. انسخ المفتاح العام إلى المنصة.", false);
        return true;
      }
      if (el && el.dataset.job) { say("بدأ الفحص. تتحدث الصفحة عند انتهائه.", false); poll(el.dataset.job, args.v); return true; }
      say("تم.", false);
      setTimeout(function () { location.reload(); }, 800);
      return true;
    }, function () { say(FIX.SBOX, true); return false; });
  }

  // --- The sealed key intake (vault/intake.py's WebCrypto v1 envelope) -------------------------
  // ECDH P-256 with sbox's intake key; HKDF-SHA256, salt = the intake id, info =
  // "trader-venue-key-v1|<venue>|<purpose>"; AES-256-GCM, a 12-byte IV, a 128-bit tag; the AAD
  // and the envelope are canonical JSON (sorted keys, no spaces); binary fields are unpadded
  // base64url. Only the sealed envelope leaves the browser.

  var ENC = new TextEncoder();

  function encodeB64(bytes) {
    var text = "";
    bytes.forEach(function (b) { text += String.fromCharCode(b); });
    return btoa(text).split("+").join("-").split("/").join("_").replace(/=+$/, "");
  }

  function decodeB64(text) {
    var plain = atob(text.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((text.length + 3) % 4));
    var out = new Uint8Array(plain.length);
    for (var i = 0; i < plain.length; i += 1) { out[i] = plain.charCodeAt(i); }
    return out;
  }

  function fingerprintOf(raw) {
    return window.crypto.subtle.digest("SHA-256", raw).then(function (digest) {
      var hex = Array.prototype.map.call(new Uint8Array(digest), function (b) {
        return ("0" + b.toString(16)).slice(-2);
      }).join("").slice(0, 16);
      return hex.match(/.{4}/g).join(" ");
    });
  }

  function seal(offer, plaintext) {
    var subtle = window.crypto.subtle;
    var raw = decodeB64(offer.publicKey);
    var curve = { name: "ECDH", namedCurve: "P-256" };
    return fingerprintOf(raw).then(function (shown) {
      if (shown !== offer.fingerprint) { throw new Error("FINGERPRINT"); }
      return Promise.all([
        subtle.importKey("raw", raw, curve, false, []),
        subtle.generateKey(curve, false, ["deriveBits"])
      ]);
    }).then(function (keys) {
      var mine = keys[1];
      return subtle.deriveBits({ name: "ECDH", public: keys[0] }, mine.privateKey, 256).then(function (bits) {
        return subtle.importKey("raw", bits, "HKDF", false, ["deriveKey"]);
      }).then(function (base) {
        return subtle.deriveKey(
          { name: "HKDF", hash: "SHA-256", salt: ENC.encode(offer.intakeId),
            info: ENC.encode("trader-venue-key-v1|" + offer.venue + "|" + offer.purpose) },
          base, { name: "AES-GCM", length: 256 }, false, ["encrypt"]);
      }).then(function (aes) {
        var iv = window.crypto.getRandomValues(new Uint8Array(12));
        var aad = ENC.encode(JSON.stringify(
          { intake_id: offer.intakeId, purpose: offer.purpose, v: 1, venue: offer.venue }));
        return Promise.all([
          subtle.encrypt({ name: "AES-GCM", iv: iv, additionalData: aad, tagLength: 128 }, aes,
                         ENC.encode(JSON.stringify(plaintext))),
          subtle.exportKey("raw", mine.publicKey),
          iv
        ]);
      }).then(function (parts) {
        return JSON.stringify({
          ciphertext: encodeB64(new Uint8Array(parts[0])),
          ephemeral_public_key: encodeB64(new Uint8Array(parts[1])),
          intake_id: offer.intakeId,
          iv: encodeB64(parts[2]),
          purpose: offer.purpose,
          v: 1,
          venue: offer.venue
        });
      });
    });
  }

  function clearFields(form) {
    form.querySelectorAll("input").forEach(function (input) { input.value = ""; });
  }

  function sealAndSend(form) {
    if (!window.crypto || !window.crypto.subtle || !window.TextEncoder) {
      say("متصفحك لا يدعم الختم. اربط المفتاح عند الراوتر: trader-vault venue connect " + form.dataset.intakeVenue, true);
      return;
    }
    var offer = {
      intakeId: form.dataset.intake, venue: form.dataset.intakeVenue, purpose: form.dataset.purpose,
      publicKey: form.dataset.publicKey, fingerprint: form.dataset.fingerprint
    };
    var plaintext = { api_key_id: form.elements.api_key_id.value.trim(), secret: form.elements.secret.value };
    if (form.elements.passphrase) { plaintext.passphrase = form.elements.passphrase.value; }
    if (!plaintext.api_key_id || !plaintext.secret || (form.elements.passphrase && !plaintext.passphrase)) {
      say("املأ كل الحقول.", true);
      return;
    }
    if (!window.confirm("تختم المفتاح لبصمة الصندوق " + offer.fingerprint + " وترسله؟ قارن البصمة بما يظهر عند الراوتر.")) { return; }
    say("جارٍ الختم...", false);
    seal(offer, plaintext).then(function (envelope) {
      plaintext = null;
      clearFields(form);
      act(form.dataset.verb, { envelope: envelope, intake_id: offer.intakeId, v: form.dataset.v });
    }, function () {
      plaintext = null;
      say("تعذّر الختم أو اختلفت البصمة. لم يُرسل شيء.", true);
    });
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
      saveNumbers(document.querySelector("form.numbers"), "numbers");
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

  function saveNumbers(form, field) {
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
    var body = { version: parseInt(form.dataset.version, 10) };
    body[field] = numbers;
    act(form.dataset.verb, body);
  }

  document.addEventListener("submit", function (ev) {
    var form = ev.target;
    ev.preventDefault();
    if (form.classList.contains("numbers")) { saveNumbers(form, "numbers"); return; }
    if (form.classList.contains("limits")) { saveNumbers(form, "limits"); return; }
    if (form.classList.contains("recipient")) {
      var to = form.elements.recipient.value.trim();
      if (to && window.confirm("تغيّر بريد الاستلام إلى " + to + "؟ يصل بريد تجربة للعنوان الجديد.")) {
        act(form.dataset.verb, { recipient: to });
      }
      return;
    }
    if (form.classList.contains("key-seal")) { sealAndSend(form); return; }
    if (form.classList.contains("key-id")) {
      var keyId = form.elements.key_id.value.trim();
      if (keyId && window.confirm("ترسل معرّف المفتاح " + keyId + " للمفتاح المولَّد داخل الصندوق؟")) {
        act(form.dataset.verb, { key_id: keyId, v: form.dataset.v }).then(function (ok) { if (ok) { form.reset(); } });
      }
      return;
    }
    if (form.classList.contains("manual")) {
      var venues = Array.prototype.map.call(form.querySelectorAll('input[name="venue"]:checked'), function (box) { return box.value; });
      var symbols = form.elements.symbols.value.split(",").map(function (s) { return s.trim().toUpperCase(); }).filter(Boolean);
      if (!venues.length || !symbols.length || symbols.length > 5) { say("اختر منصة ورمزاً واحداً على الأقل، وحتى 5 رموز.", true); return; }
      if (window.confirm("جلسة يدوية 60 دقيقة على " + venues.join("، ") + " للرموز " + symbols.join("، ") + "؟")) {
        act(form.dataset.verb, { venues: venues, symbols: symbols });
      }
      return;
    }
    if (form.classList.contains("nonparent")) {
      var release = form.elements.release_id.value.trim();
      if (!release) { return; }
      var typed = window.prompt("اكتب رقم النسخة مرة أخرى لتفعّلها: " + release);
      if (typed !== release) { say("ما كتبته لا يطابق، لم يُرسل شيء.", true); return; }
      act(form.dataset.verb, { release_id: release, typed: typed });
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
