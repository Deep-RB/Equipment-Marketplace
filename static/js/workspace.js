/* Workspace pages: confirm buttons, searchable dropdowns (Select2) and
   server-side tables (DataTables). The libraries are loaded only on pages
   that need them; everything here works without them too. */
(function () {
  "use strict";
  var textNode = document.getElementById("ui-text");
  var T = textNode ? JSON.parse(textNode.textContent) : {};
  var bangla = (document.documentElement.lang || "").indexOf("bn") === 0;
  function digits(value) {
    var s = String(value);
    return bangla ? s.replace(/\d/g, function (d) { return "০১২৩৪৫৬৭৮৯"[d]; }) : s;
  }

  // <button data-confirm="Question?"> asks before its form is sent.
  document.addEventListener("submit", function (e) {
    var button = e.submitter;
    var question = (button && button.getAttribute("data-confirm")) || e.target.getAttribute("data-confirm");
    if (question && !window.confirm(question)) e.preventDefault();
  });

  // Show the CAAB number field only when CAAB applies.
  document.querySelectorAll("[data-caab]").forEach(function (select) {
    var target = document.getElementById(select.getAttribute("data-caab"));
    function sync() { if (target) target.hidden = select.value !== "yes"; }
    select.addEventListener("change", sync);
    if (window.jQuery) window.jQuery(select).on("change", sync);
    sync();
  });

  var $ = window.jQuery;
  if (!$) return;

  if ($.fn.select2) {
    $("select.select2").each(function () {
      var $select = $(this);
      $select.select2({
        width: "100%",
        minimumResultsForSearch: 6,
        dropdownParent: $select.parent(),
        language: {
          noResults: function () { return T.noResults || "No results found"; },
          searching: function () { return T.searching || "Searching…"; }
        }
      });
    });
  }

  if (window.DataTable) {
    // Short lists rendered by the page: sort and search in the browser, keep the page's order at first.
    document.querySelectorAll("table.dt-client").forEach(function (table) {
      var rows = table.tBodies[0] ? table.tBodies[0].rows.length : 0;
      new window.DataTable(table, {
        order: [],
        paging: rows > 25,
        pageLength: 25,
        info: rows > 25,
        searching: rows > 8,
        autoWidth: false,
        language: T.dt,
        formatNumber: digits  // th data-orderable="false" is read by DataTables itself
      });
    });

    document.querySelectorAll("table[data-source]").forEach(function (table) {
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
        language: T.dt,
        formatNumber: digits,
        ajax: {
          url: table.getAttribute("data-source"),
          data: function (d) { filters.forEach(function (f) { d[f.name] = f.value; }); }
        }
      });
      filters.forEach(function (f) {
        f.addEventListener("change", function () { dt.ajax.reload(); });
        if ($) $(f).on("select2:select select2:clear", function () { dt.ajax.reload(); });
      });
    });
  }
})();
