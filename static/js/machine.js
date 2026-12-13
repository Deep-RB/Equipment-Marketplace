/* Machine pages: marketplace filters, photo gallery, availability calendar
   (FullCalendar, loaded only on pages that show one) and the listing form. */
(function () {
  "use strict";

  // A select box with data-autosubmit sends its form when it changes
  // (sort order, availability in My Equipment).
  document.querySelectorAll("[data-autosubmit]").forEach(function (select) {
    select.addEventListener("change", function () {
      var form = select.form;
      if (form) { if (form.requestSubmit) form.requestSubmit(); else form.submit(); }
    });
  });

  // On a phone the filter box starts folded (its heading shows how many filters are set).
  document.querySelectorAll("[data-filters]").forEach(function (box) {
    if (window.matchMedia("(max-width: 860px)").matches) box.open = false;
  });

  // Photo gallery: a thumbnail shows that photo in the large frame.
  document.querySelectorAll("[data-gallery]").forEach(function (gallery) {
    var main = gallery.querySelector("[data-gallery-main]");
    gallery.querySelectorAll("[data-gallery-src]").forEach(function (button) {
      button.addEventListener("click", function () {
        if (main) main.src = button.getAttribute("data-gallery-src");
      });
    });
  });

  // Listing form: price fields only with fixed rental, share fields only with partnership.
  document.querySelectorAll("[data-show-if]").forEach(function (block) {
    var box = document.getElementById(block.getAttribute("data-show-if"));
    if (!box) return;
    function sync() { block.hidden = !box.checked; }
    box.addEventListener("change", sync);
    sync();
  });

  // Picture picker: mark the chosen tile.
  document.querySelectorAll(".gallery").forEach(function (gallery) {
    gallery.addEventListener("change", function () {
      gallery.querySelectorAll(".pick").forEach(function (pick) {
        var input = pick.querySelector("input");
        pick.classList.toggle("on", !!(input && input.checked));
      });
    });
  });

  // Availability calendar.
  function iso(date) {
    var local = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
    return local.toISOString().slice(0, 10);
  }
  function startCalendars() {
    if (!window.FullCalendar) return;
    document.querySelectorAll("[data-calendar]").forEach(function (el) {
      var source = document.getElementById(el.getAttribute("data-events"));
      var events = source ? JSON.parse(source.textContent) : [];
      var startField = document.getElementById(el.getAttribute("data-select-start") || "");
      var endField = document.getElementById(el.getAttribute("data-select-end") || "");
      var calendar = new window.FullCalendar.Calendar(el, {
        initialView: "dayGridMonth",
        locale: { code: el.getAttribute("data-locale") || "en", buttonText: { today: el.getAttribute("data-today") || "Today" } },
        headerToolbar: { left: "prev,next", center: "title", right: "today" },
        height: "auto",
        fixedWeekCount: false,
        events: events,
        eventDisplay: "block",
        selectable: !!(startField && endField),
        select: function (info) {
          if (!startField || !endField) return;
          var last = new Date(info.end.getTime() - 86400000); // FullCalendar's end is the day after
          startField.value = iso(info.start);
          endField.value = iso(last);
          startField.focus();
        }
      });
      calendar.render();
    });
  }
  if (document.readyState === "complete") startCalendars();
  else window.addEventListener("load", startCalendars);
})();
