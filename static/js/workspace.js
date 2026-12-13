/* Workspace pages: confirm buttons, dialogs, auto-submitting pickers and
   fields that show or hide others. Dropdowns, tables and calendars are set up
   by ui.js on every page. Everything here works without JavaScript too. */
(function () {
  "use strict";

  // <button data-confirm="Question?"> asks before its form is sent.
  document.addEventListener("submit", function (e) {
    var button = e.submitter;
    var question = (button && button.getAttribute("data-confirm")) || e.target.getAttribute("data-confirm");
    if (question && !window.confirm(question)) e.preventDefault();
  });

  // <form data-autosubmit> (a period or machine picker) reloads as soon as a
  // value changes; without JavaScript its Show button does the same.
  document.querySelectorAll("form[data-autosubmit]").forEach(function (form) {
    form.addEventListener("change", function (e) {
      if (e.target.type === "date" && e.target.value && !e.target.checkValidity()) return;
      form.submit();
    });
  });

  // Show the CAAB number field only when CAAB applies.
  document.querySelectorAll("[data-caab]").forEach(function (select) {
    var target = document.getElementById(select.getAttribute("data-caab"));
    function sync() { if (target) target.hidden = select.value !== "yes"; }
    select.addEventListener("change", sync);
    if (window.jQuery) window.jQuery(select).on("change", sync);
    sync();
  });

  // Confirm dialogs, as in the prototype: a button with data-dialog="kind" opens
  // <dialog id="dlg-kind">, sends its form to data-url and fills [data-fill] from
  // the button's data-* values. The submit button waits until every check is
  // ticked and every required note is written.
  var labelsNode = document.getElementById("check-labels");
  var CHECK_LABELS = labelsNode ? JSON.parse(labelsNode.textContent) : {};
  function ready(dialog) {
    var form = dialog.querySelector("form");
    var ok = Array.prototype.every.call(form.querySelectorAll('input[type="checkbox"]'), function (b) { return b.checked; })
      && Array.prototype.every.call(form.querySelectorAll("[required]"), function (f) { return f.value.trim() !== ""; });
    var submit = form.querySelector("[data-submit]");
    if (submit) submit.disabled = !ok;
  }
  function openDialog(button) {
    var dialog = document.getElementById("dlg-" + button.getAttribute("data-dialog"));
    if (!dialog || typeof dialog.showModal !== "function") return;
    var form = dialog.querySelector("form");
    form.reset();
    // setAttribute: the form has an input named "action", which hides form.action.
    if (button.getAttribute("data-url")) form.setAttribute("action", button.getAttribute("data-url"));
    dialog.querySelectorAll("[data-fill]").forEach(function (el) {
      el.textContent = button.getAttribute("data-" + el.getAttribute("data-fill")) || "";
    });
    dialog.querySelectorAll("[data-value]").forEach(function (el) {
      el.value = button.getAttribute("data-" + el.getAttribute("data-value")) || "";
    });
    var verified = button.getAttribute("data-verified") === "1";
    dialog.querySelectorAll("[data-if-verified]").forEach(function (el) { el.hidden = !verified; });
    dialog.querySelectorAll("[data-if-not-verified]").forEach(function (el) { el.hidden = verified; });
    var box = dialog.querySelector("[data-checks]");
    if (box) {
      box.textContent = "";
      JSON.parse(button.getAttribute("data-checks") || "[]").forEach(function (key) {
        var label = document.createElement("label"), input = document.createElement("input"), text = document.createElement("span");
        label.className = "check";
        input.type = "checkbox"; input.name = "checks"; input.value = key;
        text.textContent = CHECK_LABELS[key] || key;
        label.appendChild(input); label.appendChild(text); box.appendChild(label);
      });
    }
    ready(dialog);
    dialog.showModal();
    var first = form.querySelector('input[type="checkbox"], textarea, select');
    if (first) first.focus();
  }
  document.addEventListener("click", function (e) {
    var opener = e.target.closest("[data-dialog]");
    if (opener) { e.preventDefault(); openDialog(opener); return; }
    var closer = e.target.closest("[data-close]");
    if (closer && closer.closest("dialog")) { closer.closest("dialog").close(); return; }
    if (e.target.tagName === "DIALOG") e.target.close();  // a click on the backdrop
  });
  document.querySelectorAll("dialog.dialog").forEach(function (dialog) {
    dialog.addEventListener("input", function () { ready(dialog); });
    dialog.addEventListener("change", function () { ready(dialog); });
    // A dialog whose form came back with errors opens again by itself.
    if (dialog.hasAttribute("data-open") && typeof dialog.showModal === "function") dialog.showModal();
  });

  // <input type="checkbox" data-shows="id"> shows the element with that id only while ticked.
  document.querySelectorAll("input[data-shows]").forEach(function (box) {
    var target = document.getElementById(box.getAttribute("data-shows"));
    function sync() { if (target) target.hidden = !box.checked; }
    box.addEventListener("change", sync);
    box.form && box.form.addEventListener("reset", function () { setTimeout(sync, 0); });
    sync();
  });
})();
