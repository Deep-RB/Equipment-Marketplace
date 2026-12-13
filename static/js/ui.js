/* MAKRON's widgets: searchable dropdowns (Select2), sortable tables
   (DataTables), calendars (FullCalendar) and date pickers (flatpickr), drawn in
   the site's own colours (site.css) and words (apps/core/vendor.py: words).
   A library comes from its pinned address, checked with SRI, and only when the
   page holds something that needs it; a page that asked for one up front
   (partials/vendor.html) already has it. Without JavaScript, or if a library
   cannot be fetched, every control stays the plain HTML one and still works. */
(function () {
  "use strict";

  function json(id) {
    var node = document.getElementById(id);
    try { return node ? JSON.parse(node.textContent) : {}; } catch (e) { return {}; }
  }
  var LIBS = json("vendor-libs");
  var T = json("ui-text");
  var bangla = (document.documentElement.lang || "").indexOf("bn") === 0;
  var BN = "০১২৩৪৫৬৭৮৯";
  function digits(value) {
    var s = String(value);
    return bangla ? s.replace(/\d/g, function (d) { return BN[d]; }) : s;
  }
  function words(group, key, fallback) { return (T[group] && T[group][key]) || fallback; }

  // ---------- loading ----------

  var READY = {
    jquery: function () { return !!window.jQuery; },
    select2: function () { return !!(window.jQuery && window.jQuery.fn.select2); },
    datatables: function () { return !!window.DataTable; },
    calendar: function () { return !!window.FullCalendar; },
    datepicker: function () { return !!(window.flatpickr && window.flatpickr.l10ns && window.flatpickr.l10ns.bn); }
  };
  var loading = {};

  function addCss(file) {
    if (document.querySelector('link[href="' + file[0] + '"]')) return;
    var link = document.createElement("link");
    link.rel = "stylesheet";
    link.href = file[0];
    link.integrity = file[1];
    link.crossOrigin = "anonymous";
    link.referrerPolicy = "no-referrer";
    // Before the site's styles, so MAKRON's theme wins over the library's own.
    var ours = document.querySelector('link[href*="css/makron.css"]');
    if (ours) ours.parentNode.insertBefore(link, ours); else document.head.appendChild(link);
  }

  function addScript(file) {
    return new Promise(function (resolve, reject) {
      var script = document.createElement("script");
      script.src = file[0];
      script.integrity = file[1];
      script.crossOrigin = "anonymous";
      script.referrerPolicy = "no-referrer";
      script.async = false;
      script.onload = function () { resolve(); };
      script.onerror = function () { reject(new Error("Could not load " + file[0])); };
      document.head.appendChild(script);
    });
  }

  function load(name) {
    if (loading[name]) return loading[name];
    var lib = LIBS[name] || {};
    loading[name] = Promise.all((lib.needs || []).map(load)).then(function () {
      (lib.css || []).forEach(addCss);
      if (READY[name]()) return;
      return (lib.js || []).reduce(function (chain, file) {
        return chain.then(function () { return addScript(file); });
      }, Promise.resolve());
    });
    return loading[name];
  }

  function quietly(error) { if (window.console) window.console.warn(error); }

  // ---------- Select2: every dropdown ----------

  // Dropdowns that sit in a line with other controls keep their own width.
  var INLINE = ".row > select, label.inline select, label.sort select, td select, #reviews select, select[data-inline]";

  function skipSelect(el) {
    return el.hasAttribute("data-native") || el.size > 1 || el.classList.contains("select2-hidden-accessible") ||
      !!el.closest("[data-native], .dt-length, .flatpickr-calendar, template");
  }

  // A compact dropdown's list is as wide as its longest choice, and moves left
  // rather than run off the screen (the sort menu at the right edge, say).
  function keepInView($el) {
    var $ = window.jQuery;
    function fit() {
      var s2 = $el.data("select2");
      var dropdown = s2 && s2.$dropdown && s2.$dropdown[0];
      var holder = dropdown && dropdown.parentNode;
      if (!holder || !holder.style) return;
      holder.style.marginLeft = "0px";
      var over = dropdown.getBoundingClientRect().right - (document.documentElement.clientWidth - 8);
      if (over > 0) holder.style.marginLeft = -over + "px";
    }
    $el.on("select2:open", function () {
      $el.data("select2").$dropdown.addClass("select2-dropdown-inline");
      fit();
      $(window).on("scroll.makronfit resize.makronfit", fit);
    }).on("select2:close", function () { $(window).off(".makronfit"); });
  }

  function selects(root) {
    var $ = window.jQuery;
    if (!$ || !$.fn.select2) return;
    (root || document).querySelectorAll("select").forEach(function (el) {
      if (skipSelect(el)) return;
      var $el = $(el);
      var inline = el.matches(INLINE);
      var grow = el.classList.contains("grow");
      var dialog = el.closest("dialog");
      $el.select2({
        width: grow ? "auto" : inline ? "element" : "100%",
        dropdownAutoWidth: inline,
        minimumResultsForSearch: el.hasAttribute("data-search") ? 0 : 8,
        dropdownParent: dialog ? $(dialog) : $(document.body),
        language: {
          noResults: function () { return words("select2", "noResults", "No results found"); },
          searching: function () { return words("select2", "searching", "Searching…"); },
          loadingMore: function () { return words("select2", "loadingMore", "Loading more…"); },
          errorLoading: function () { return words("select2", "errorLoading", "The results could not be loaded."); },
          removeAllItems: function () { return words("select2", "removeAllItems", "Remove all items"); },
          removeItem: function () { return words("select2", "removeItem", "Remove item"); },
          search: function () { return words("select2", "search", "Search"); }
        }
      });
      if (inline) keepInView($el);
      var box = $el.next(".select2-container");
      if (inline) box.addClass("select2-inline");
      if (grow) box.addClass("grow");
      if (el.closest(".has-error")) box.addClass("has-error");
      // Select2 tells jQuery about a change; tell the page's own scripts too
      // (auto-submitting filters, live estimates, table filters).
      $el.on("select2:select select2:unselect select2:clear", function () {
        el.dispatchEvent(new Event("change", { bubbles: true }));
      });
    });
  }

  // A form reset puts the plain selects back; show that in Select2 too.
  document.addEventListener("reset", function (e) {
    setTimeout(function () {
      if (window.jQuery) window.jQuery(e.target).find("select.select2-hidden-accessible").trigger("change.select2");
      e.target.querySelectorAll && e.target.querySelectorAll("input").forEach(function (input) {
        if (input._flatpickr) input._flatpickr.setDate(input.value || null, false);
      });
    }, 0);
  }, true);

  // ---------- DataTables: lists ----------

  function tables() {
    if (!window.DataTable) return;
    var language = T.dt || {};
    // Short lists rendered by the page: sort and search in the browser, keep the page's order at first.
    document.querySelectorAll("table.dt-client").forEach(function (table) {
      if (table.classList.contains("dataTable")) return;
      var rows = table.tBodies[0] ? table.tBodies[0].rows.length : 0;
      new window.DataTable(table, {
        order: [],
        paging: rows > 25,
        pageLength: 25,
        info: rows > 25,
        searching: rows > 8,
        autoWidth: false,
        language: language,
        formatNumber: digits  // th data-orderable="false" is read by DataTables itself
      });
    });

    // Long lists: the server pages, sorts and searches (see each view's *_data JSON).
    document.querySelectorAll("table[data-source]").forEach(function (table) {
      if (table.classList.contains("dataTable")) return;
      var columns = Array.prototype.map.call(table.querySelectorAll("thead th"), function (th) {
        return { data: th.getAttribute("data-name"), orderable: th.getAttribute("data-orderable") !== "false" };
      });
      var filters = document.querySelectorAll('[data-dt-filter="' + table.id + '"]');
      var dt = new window.DataTable(table, {
        serverSide: true,
        processing: true,
        searchDelay: 350,
        pageLength: 25,
        lengthMenu: [10, 25, 50, 100],
        autoWidth: false,
        order: JSON.parse(table.getAttribute("data-order") || "[]"),
        columns: columns,
        language: language,
        formatNumber: digits,
        ajax: {
          url: table.getAttribute("data-source"),
          data: function (d) { filters.forEach(function (f) { d[f.name] = f.value; }); }
        }
      });
      filters.forEach(function (f) { f.addEventListener("change", function () { dt.ajax.reload(); }); });
    });
  }

  // ---------- FullCalendar: availability ----------

  function iso(date) {
    var local = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
    return local.toISOString().slice(0, 10);
  }

  function setDate(field, value) {
    if (!field) return;
    if (field._flatpickr) { field._flatpickr.setDate(value, true); return; }
    field.value = value;
    field.dispatchEvent(new Event("change", { bubbles: true }));
  }

  var BN_DAYS = ["রবি", "সোম", "মঙ্গল", "বুধ", "বৃহঃ", "শুক্র", "শনি"];

  function calendars() {
    if (!window.FullCalendar) return;
    document.querySelectorAll("[data-calendar]").forEach(function (el) {
      if (el.classList.contains("fc")) return;
      var source = document.getElementById(el.getAttribute("data-events"));
      var events = source ? JSON.parse(source.textContent) : [];
      var startField = document.getElementById(el.getAttribute("data-select-start") || "");
      var endField = document.getElementById(el.getAttribute("data-select-end") || "");
      var picking = !!(startField && endField);
      var calendar = new window.FullCalendar.Calendar(el, {
        initialView: "dayGridMonth",
        locale: {
          code: bangla ? "bn" : "en",
          buttonText: {
            today: words("calendar", "today", "Today"),
            month: words("calendar", "month", "Month"),
            list: words("calendar", "list", "List")
          },
          moreLinkText: function (n) { return "+" + digits(n) + " " + words("calendar", "more", "more"); },
          noEventsText: words("calendar", "noEvents", "Nothing booked this month"),
          allDayText: words("calendar", "allDay", "All day")
        },
        headerToolbar: { left: "prev,next today", center: "title", right: "dayGridMonth,listMonth" },
        // The browser's short Bangla weekdays (বৃহস্পতি…) are too wide for a month grid.
        dayHeaderContent: bangla ? function (arg) { return BN_DAYS[arg.date.getDay()]; } : undefined,
        height: "auto",
        fixedWeekCount: false,
        dayMaxEvents: 3,
        events: events,
        eventDisplay: "block",
        eventDidMount: function (info) { info.el.title = info.event.title; },
        selectable: picking,
        unselectAuto: false,
        select: function (info) {
          var last = new Date(info.end.getTime() - 86400000); // FullCalendar's end is the day after
          setDate(startField, iso(info.start));
          setDate(endField, iso(last));
          var shown = (startField._flatpickr && startField._flatpickr.altInput) || startField;
          shown.scrollIntoView({ block: "nearest", behavior: "smooth" });
        }
      });
      calendar.render();
    });
  }

  // ---------- flatpickr: date fields ----------

  function datepickers() {
    var fp = window.flatpickr;
    if (!fp) return;
    var locale = bangla && fp.l10ns.bn ? fp.l10ns.bn : fp.l10ns.default;
    var fields = document.querySelectorAll('input[type="date"]');
    fields.forEach(function (input) {
      if (input._flatpickr || input.hasAttribute("data-native") || input.closest("[data-native]")) return;
      var label = input.id ? document.querySelector('label[for="' + input.id + '"]') : null;
      fp(input, {
        locale: locale,
        dateFormat: "Y-m-d",
        altInput: true,
        altFormat: "j M Y",
        altInputClass: "date-alt",
        minDate: input.min || null,
        maxDate: input.max || null,
        monthSelectorType: "static",
        // Shown dates use Bangla digits on Bangla pages; the value sent stays YYYY-MM-DD.
        formatDate: function (date, format) {
          var text = fp.formatDate(date, format, locale);
          return format === "Y-m-d" ? text : digits(text);
        },
        onDayCreate: function (_d, _s, _fp, day) { if (bangla) day.textContent = digits(day.textContent); },
        onReady: function (_d, _s, instance) {
          // Phones get the system date picker (mobileInput); elsewhere the field shown is altInput.
          var shown = instance.mobileInput || instance.altInput;
          if (!shown) return;
          if (input.id) {
            shown.id = input.id + "-shown";
            if (label) label.htmlFor = shown.id;
          }
          ["aria-label", "aria-describedby", "aria-invalid"].forEach(function (name) {
            if (input.hasAttribute(name)) shown.setAttribute(name, input.getAttribute(name));
          });
          if (shown === instance.mobileInput) {
            if (input.required) shown.required = true;
            return;
          }
          shown.placeholder = input.placeholder || words("date", "choose", "Choose a date");
          // Not read-only, so the browser still checks "required"; typing is replaced by the picker.
          shown.removeAttribute("readonly");
          shown.setAttribute("inputmode", "none");
          shown.setAttribute("autocomplete", "off");
          shown.addEventListener("keydown", function (e) {
            if (e.key === "Tab" || e.key === "Escape" || e.ctrlKey || e.metaKey || e.altKey) return;
            e.preventDefault();
            if (e.key === "Backspace" || e.key === "Delete") instance.clear();
            else instance.open();
          });
        }
      });
    });

    // A start date moves the earliest end date it allows (start/end, block-start/block-end…).
    fields.forEach(function (start) {
      var match = /^(.*)start$/.exec(start.name || "");
      if (!match || !start._flatpickr || !start.form) return;
      var end = start.form.querySelector('input[name="' + match[1] + 'end"]');
      if (!end || !end._flatpickr) return;
      var floor = end.getAttribute("min") || null;
      function sync() { end._flatpickr.set("minDate", start.value || floor); }
      start.addEventListener("change", sync);
      if (start.value) sync();
    });
  }

  // ---------- start ----------

  function start() {
    var needSelects = Array.prototype.some.call(document.querySelectorAll("select"), function (el) {
      return !skipSelect(el);
    });
    var picked = needSelects ? load("select2").then(function () { selects(); }) : Promise.resolve();
    picked = picked.catch(quietly);
    // Tables after dropdowns, so a dropdown on a table's later page is themed too.
    if (document.querySelector("table.dt-client, table[data-source]")) {
      picked.then(function () { return load("datatables"); }).then(tables).catch(quietly);
    }
    var dated = Promise.resolve();
    if (document.querySelector('input[type="date"]:not([data-native])')) {
      dated = load("datepicker").then(datepickers).catch(quietly);
    }
    if (document.querySelector("[data-calendar]")) {
      // After the date pickers, so picking days on the calendar fills them.
      dated.then(function () { return load("calendar"); }).then(calendars).catch(quietly);
    }
  }

  window.MAKRON = window.MAKRON || {};
  window.MAKRON.widgets = { load: load, selects: selects, digits: digits };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
