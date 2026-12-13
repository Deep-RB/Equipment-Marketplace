/* Set the colour theme before the page paints, so there is no flash. Loaded in <head>
   without defer; a file rather than inline code so the Content-Security-Policy can forbid inline scripts. */
(function () {
  var t; try { t = localStorage.getItem("makron-theme"); } catch (e) {}
  if (t !== "dark" && t !== "light") t = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  document.documentElement.dataset.theme = t;
})();
