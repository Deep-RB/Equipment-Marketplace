/* Live figures as the renter types: the rental estimate (the prototype's RentBody)
   and the partnership share calculation (partner.tsx: shareCalc, LiveCalc).
   The server works everything out again when the form is sent. */
(function () {
  "use strict";
  var bangla = (document.documentElement.lang || "").indexOf("bn") === 0;
  var BN = "০১২৩৪৫৬৭৮৯";
  function digits(text) { return bangla ? String(text).replace(/[0-9]/g, function (d) { return BN[d]; }) : String(text); }
  function group(whole) {  // 1234567 -> 12,34,567 (lakh grouping, as the money filter)
    var s = String(whole);
    if (s.length <= 3) return s;
    var head = s.slice(0, -3), tail = s.slice(-3), parts = [];
    while (head.length > 2) { parts.unshift(head.slice(-2)); head = head.slice(0, -2); }
    if (head) parts.unshift(head);
    return parts.concat([tail]).join(",");
  }
  function money(paisa) {
    var whole = Math.floor(paisa / 100), cents = paisa % 100;
    return digits("৳" + group(whole) + (cents ? "." + String(cents).padStart(2, "0") : ""));
  }

  // ---- fixed rental estimate ----
  var box = document.getElementById("estimate");
  var form = document.getElementById("rent-form");
  if (box && form) rentEstimate(box, form);
  // ---- partnership share ----
  var calc = document.getElementById("share-calc");
  var proposal = document.getElementById("propose-form");
  if (calc && proposal) shareCalc(calc, proposal);

  function rentEstimate(box, form) {
    var unit = box.dataset.unit, rate = Number(box.dataset.rate), hours = Number(box.dataset.hours);
    var min = Number(box.dataset.min), max = Number(box.dataset.max);
    var start = form.querySelector('[name="start"]'), end = form.querySelector('[name="end"]');
    var error = document.getElementById("range-error");
    function update() {
      var a = Date.parse(start.value), b = Date.parse(end.value);
      var days = a && b && b >= a ? Math.round((b - a) / 864e5) + 1 : 0;
      var total = !days ? 0 : unit === "hour" ? rate * hours * days : unit === "month" ? rate * Math.ceil(days / 30) : rate * days;
      box.querySelector('[data-out="duration"]').textContent = days ? digits(days) + " " + (days === 1 ? box.dataset.day : box.dataset.days) : "—";
      box.querySelector('[data-out="total"]').textContent = days ? money(total) : "—";
      if (error) error.hidden = !(days && (days < min || days > max));
      if (start.value) end.min = start.value;
    }
    start.addEventListener("input", update);
    end.addEventListener("input", update);
    update();
  }

  function shareCalc(box, form) {
    function paisa(name) {  // "12,500.5" -> 1250050
      var field = form.querySelector('[name="' + name + '"]');
      var n = field ? Number(String(field.value).replace(/,/g, "")) : 0;
      return isFinite(n) && n > 0 ? Math.round(n * 100) : 0;
    }
    var error = document.getElementById("share-error");
    function out(key, text) { box.querySelector('[data-out="' + key + '"]').textContent = text; }
    function update() {
      var picked = form.querySelector('[name="model"]:checked');
      var model = picked ? picked.value : box.dataset.model;
      var revenue = paisa("revenue"), costs = paisa("raw") + paisa("labour") + paisa("power") + paisa("other");
      var profit = revenue - costs, pctField = form.querySelector('[name="pct"]');
      var pct = Number(pctField.value) || 0;
      var base = model === "revenue" ? revenue : Math.max(profit, 0);
      var owner = Math.floor((base * Math.round(pct * 100) + 5000) / 10000);
      var badge = box.querySelector('[data-out="model"]');
      badge.textContent = model === "revenue" ? badge.dataset.revenue : badge.dataset.profit;
      out("revenue", money(revenue));
      out("costs", "− " + money(costs));
      out("profit", (profit < 0 ? "−" : "") + money(Math.abs(profit)));
      box.querySelector('[data-out="profit"]').classList.toggle("err", profit < 0);
      out("pct", digits(pct) + "%");
      out("owner", money(owner));
      out("renter", money(base - owner));
      box.querySelectorAll("[data-profit-only]").forEach(function (el) { el.hidden = model !== "profit"; });
      box.querySelectorAll("[data-revenue-only]").forEach(function (el) { el.hidden = model !== "revenue"; });
      box.querySelector("[data-costs-note]").hidden = !(model === "revenue" && costs > 0);
      form.querySelectorAll(".choice").forEach(function (label) {
        label.classList.toggle("on", label.querySelector("input").checked);
      });
      var problem = model === "profit" && revenue > 0 && profit <= 0 ? error.dataset.profit
        : pctField.value !== "" && !(pct > 0 && pct < 100) ? error.dataset.pct : "";
      error.textContent = problem;
      error.hidden = !problem;
      var submit = form.querySelector('[type="submit"]');
      if (submit) submit.disabled = !!problem;
      var start = form.querySelector('[name="start"]'), end = form.querySelector('[name="end"]');
      if (start && end && start.value) end.min = start.value;
    }
    form.addEventListener("input", update);
    form.addEventListener("change", update);
    update();
  }
})();
