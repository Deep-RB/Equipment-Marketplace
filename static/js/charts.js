/* Dashboard charts (the prototype's charts.tsx): the marks are drawn by the
   server as plain HTML; this adds the hover / focus tooltip and the
   "Show table" switch. Without it the chart still reads with a screen reader. */
(function () {
  "use strict";
  document.querySelectorAll("[data-chart]").forEach(function (chart) {
    var tip = document.createElement("div");
    tip.className = "chart-tip";
    tip.setAttribute("role", "status");
    tip.hidden = true;
    chart.appendChild(tip);

    function place(mark, e) {
      var box = chart.getBoundingClientRect(), r = mark.getBoundingClientRect();
      var x = e && e.clientX != null ? e.clientX : r.left + r.width / 2;
      var y = e && e.clientY != null ? e.clientY : r.top;
      tip.textContent = mark.getAttribute("data-tip");
      tip.style.left = Math.min(Math.max(x - box.left, 70), box.width - 70) + "px";
      tip.style.top = (y - box.top) + "px";
      tip.hidden = false;
    }
    function hide() { tip.hidden = true; }
    chart.querySelectorAll("[data-tip]").forEach(function (mark) {
      mark.addEventListener("mouseenter", function (e) { place(mark, e); });
      mark.addEventListener("mousemove", function (e) { place(mark, e); });
      mark.addEventListener("mouseleave", hide);
      mark.addEventListener("focus", function () { place(mark); });
      mark.addEventListener("blur", hide);
    });

    var toggle = chart.querySelector("[data-chart-toggle]");
    var body = chart.querySelector("[data-chart-body]"), table = chart.querySelector("[data-chart-table]");
    if (toggle && body && table) {
      toggle.hidden = false;
      toggle.addEventListener("click", function () {
        var asTable = toggle.getAttribute("aria-pressed") !== "true";
        toggle.setAttribute("aria-pressed", asTable ? "true" : "false");
        toggle.textContent = toggle.getAttribute(asTable ? "data-show-chart" : "data-show-table");
        body.hidden = asTable;
        table.hidden = !asTable;
        hide();
      });
    }
  });
})();
