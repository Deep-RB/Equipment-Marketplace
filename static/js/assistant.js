/* The rule-based assistant (the prototype's chat.tsx). The conversation is kept
   for this tab in sessionStorage, so it survives moving to another page: a
   recommendation opens Explore behind the chat, as in the prototype. */
(function () {
  "use strict";

  var root = document.querySelector("[data-assistant]");
  if (!root) return;
  var KEY = "makron-chat";
  var panel = root.querySelector(".chat-panel");
  var log = root.querySelector(".chat-log");
  var examples = root.querySelector("[data-chat-examples]");
  var form = root.querySelector("[data-chat-form]");
  var input = form.querySelector("input[name=message]");
  var sendButton = form.querySelector("button[type=submit]");
  var toggle = root.querySelector("[data-chat-toggle]");
  var narrow = function () { return window.innerWidth <= 860; };
  var state = load();
  var busy = false;

  function load() {
    try {
      var saved = JSON.parse(sessionStorage.getItem(KEY) || "null");
      if (saved && Array.isArray(saved.turns)) return saved;
    } catch (e) { /* storage blocked or damaged: start afresh */ }
    return { open: false, context: {}, turns: [] };
  }

  function save() {
    try {
      state.turns = state.turns.slice(-30);
      sessionStorage.setItem(KEY, JSON.stringify(state));
    } catch (e) { /* the chat still works, it just isn't kept */ }
  }

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  }

  function render() {
    log.querySelectorAll(".user, .turn, .busy").forEach(function (n) { n.remove(); });
    examples.hidden = state.turns.length > 0;
    state.turns.forEach(function (turn, i) {
      if (turn.me) { log.appendChild(el("p", "user", turn.text)); return; }
      var box = el("div", "turn");
      box.appendChild(el("p", "bot", turn.reply));
      // Machine cards come rendered (and escaped) by the server.
      if (turn.html) box.insertAdjacentHTML("beforeend", turn.html);
      if (turn.links && turn.links.length) {
        var links = el("div", "chips");
        turn.links.forEach(function (l) {
          var a = el("a", "go", l.label + " →");
          a.href = l.href;
          a.setAttribute("data-chat-leave", "");
          links.appendChild(a);
        });
        box.appendChild(links);
      }
      if (i === state.turns.length - 1 && turn.options && turn.options.length) {
        var chips = el("div", "chips");
        turn.options.forEach(function (o) {
          var b = el("button", null, o.label);
          b.type = "button";
          b.addEventListener("click", function () { send(o.send); });
          chips.appendChild(b);
        });
        box.appendChild(chips);
      }
      log.appendChild(box);
    });
    if (busy) log.appendChild(el("p", "bot busy", "…"));
    log.scrollTop = log.scrollHeight;
  }

  function setOpen(open, focus) {
    state.open = open;
    panel.hidden = !open;
    toggle.setAttribute("aria-expanded", open ? "true" : "false");
    root.querySelector("[data-chat-icon]").style.display = open ? "none" : "";
    root.querySelector("[data-chat-x]").hidden = !open;
    root.classList.toggle("open", open);
    save();
    if (open) {
      render();
      if (focus) input.focus({ preventScroll: true });
    }
  }

  function here(href) {
    var url = new URL(href, location.href);
    return url.pathname + url.search === location.pathname + location.search;
  }

  function send(message) {
    if (!message) {                       // "Start over"
      state = { open: true, context: {}, turns: [] };
      save(); render(); input.focus();
      return;
    }
    if (busy) return;
    input.value = "";
    sendButton.disabled = true;
    busy = true;
    state.turns.push({ me: true, text: message });
    save(); render();
    fetch(root.dataset.url, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": form.querySelector("[name=csrfmiddlewaretoken]").value },
      body: JSON.stringify({ message: message, context: state.context })
    }).then(function (response) {
      return response.json().then(function (data) {
        if (!response.ok) throw new Error(data.error || root.dataset.error);
        return data;
      });
    }).then(function (data) {
      state.context = data.context || {};
      state.turns.push({ reply: data.reply, html: data.html, links: data.links, options: data.options });
      busy = false;
      save(); render();
      // Show the sector behind the chat, as the prototype does.
      if (data.explore && !here(data.links[0].href)) location.href = data.links[0].href;
    }).catch(function (error) {
      state.turns.push({ reply: error.message || root.dataset.error, links: [], options: [] });
      busy = false;
      save(); render();
    });
  }

  toggle.addEventListener("click", function () { setOpen(!state.open, true); });
  root.querySelector("[data-chat-close]").addEventListener("click", function () { setOpen(false); toggle.focus(); });
  panel.addEventListener("keydown", function (e) {
    if (e.key === "Escape") { setOpen(false); toggle.focus(); }
  });
  examples.querySelectorAll("button").forEach(function (b) {
    b.addEventListener("click", function () { send(b.textContent.trim()); });
  });
  input.addEventListener("input", function () { sendButton.disabled = busy || !input.value.trim(); });
  form.addEventListener("submit", function (e) {
    e.preventDefault();
    var text = input.value.trim();
    if (text) send(text);
  });
  // On a phone, following a link from the chat closes it.
  log.addEventListener("click", function (e) {
    if (e.target.closest("[data-chat-leave]") && narrow()) { state.open = false; save(); }
  });

  if (state.open) setOpen(true, false);
})();
