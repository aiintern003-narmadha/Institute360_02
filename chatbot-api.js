// Connects the existing chat popup to the FastAPI backend.
(() => {
  const API = "http://127.0.0.1:8010/ask";
  let busy = false;

  const getInput = () =>
    document.querySelector('[placeholder^="Type your question"]');

  // The message area is the block that holds the welcome text.
  let box = null;
  function getBox() {
    if (box && box.isConnected) return box;
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      if (walker.currentNode.textContent.includes("Welcome to Institute360")) {
        let el = walker.currentNode.parentElement;
        while (el.parentElement && !el.parentElement.contains(getInput())) {
          el = el.parentElement;
        }
        return (box = el);
      }
    }
    return null;
  }

  function addMessage(text, mine) {
    const div = document.createElement("div");
    div.textContent = text;
    div.style.cssText =
      "margin:8px 0;padding:8px 12px;border-radius:10px;white-space:pre-wrap;color:#111;" +
      (mine ? "background:#dbe6ff;margin-left:40px" : "background:#f1f3f6;margin-right:40px");
    const area = getBox();
    area.style.overflowY = "auto";
    area.appendChild(div);
    area.scrollTop = area.scrollHeight;
    return div;
  }

  async function send() {
    const input = getInput();
    const question = input.value.trim();
    if (!question || busy || !getBox()) return;
    busy = true;
    input.value = "";
    addMessage(question, true);
    const reply = addMessage("Thinking...", false);
    try {
      const res = await fetch(API, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || res.status);
      reply.textContent = data.answer +
        (data.sources.length ? "\n\nSources: " + data.sources.join(", ") : "");
    } catch (err) {
      reply.textContent = "Sorry, I could not get an answer. " + err.message;
    } finally {
      busy = false;
    }
  }

  // Capture phase on window, so older handlers in chatbot.js do not also reply.
  function intercept(e) {
    const input = getInput();
    if (!input) return;
    const isEnter = e.type === "keydown" && e.key === "Enter" && e.target === input;
    const button = e.type === "click" && e.target.closest("button");
    const isSend = button && button.textContent.trim() === "Send";
    const isSubmit = e.type === "submit" && e.target.contains(input);
    if (isEnter || isSend || isSubmit) {
      e.preventDefault();
      e.stopImmediatePropagation();
      send();
    }
  }
  ["click", "keydown", "submit"].forEach((t) => window.addEventListener(t, intercept, true));
})();