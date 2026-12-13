/* Machine pages: marketplace filters, photo gallery and the listing form.
   The availability calendar is set up by ui.js. */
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

})();
