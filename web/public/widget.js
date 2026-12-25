// The chat button for a client's website:
//   <script src="https://YOUR-SAHAY-ADDRESS/widget.js" data-key="wk_..." async></script>
// The chat itself runs in a frame, so this page cannot read it and it cannot read this page.
(function () {
  "use strict";
  var me = document.currentScript;
  var key = me && me.getAttribute("data-key");
  if (!key || !/^wk_[\w-]{20,40}$/.test(key) || document.getElementById("sahay-chat")) return;
  var home = new URL(me.src).origin;
  var label = me.getAttribute("data-label") || "Ask a question";

  function style(el, rules) { for (var name in rules) el.style.setProperty(name, rules[name]); }

  function start() {
    var box = document.createElement("div");
    box.id = "sahay-chat";
    style(box, { position: "fixed", right: "16px", bottom: "16px", "z-index": "2147483000", display: "grid", "justify-items": "end", gap: "10px" });

    var button = document.createElement("button");
    button.type = "button";
    button.textContent = label;
    button.setAttribute("aria-expanded", "false");
    style(button, { "min-height": "48px", padding: "0 20px", border: "2px solid #fff", "border-radius": "8px", background: "#0f5c55", color: "#fff",
      font: "600 16px/1.2 system-ui, sans-serif", cursor: "pointer", "box-shadow": "0 4px 16px rgba(0,0,0,.2)" });

    var frame = null;
    function show(open) {
      if (open && !frame) { // nothing is loaded from Sahay before the visitor asks for the chat
        frame = document.createElement("iframe");
        frame.title = "Chat";
        frame.src = home + "/widget/" + key;
        frame.referrerPolicy = "no-referrer";
        style(frame, { width: "min(380px, calc(100vw - 32px))", height: "min(560px, calc(100vh - 100px))", border: "1px solid #c9d3ce",
          "border-radius": "10px", background: "#fff", "box-shadow": "0 8px 32px rgba(0,0,0,.2)" });
        box.insertBefore(frame, button);
      }
      if (frame) frame.style.display = open ? "block" : "none";
      button.textContent = open ? "Close the chat" : label;
      button.setAttribute("aria-expanded", String(open));
    }
    button.addEventListener("click", function () { show(button.getAttribute("aria-expanded") !== "true"); });
    box.addEventListener("keydown", function (e) { if (e.key === "Escape") { show(false); button.focus(); } });
    box.appendChild(button);
    document.body.appendChild(box);
  }
  if (document.body) start(); else document.addEventListener("DOMContentLoaded", start);
})();
