"use strict";

const form = document.querySelector("#review");
const source = document.querySelector("#source");
const status = document.querySelector("#status");
const results = document.querySelector("#results");
const cards = document.querySelector("#cards");
const submit = form.querySelector('button[type="submit"]');
let activeRequest;

function updateCount() {
  document.querySelector("#count").textContent = `${source.value.length} / ${source.maxLength}`;
}

function showStatus(message, error = false) {
  status.textContent = message;
  status.dataset.error = String(error);
  status.hidden = !message;
}

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function sentenceColumn(result, field, title) {
  const column = element("div");
  const sentence = element("p", undefined, "sentence");
  const characters = Array.from(result[field]);
  let cursor = 0;
  for (const edit of result.errors) {
    const start = field === "original" ? edit.start : edit.corrected_start;
    const end = field === "original" ? edit.end : edit.corrected_end;
    sentence.append(characters.slice(cursor, start).join(""));
    if (start < end) sentence.append(element("mark", characters.slice(start, end).join(""), field));
    cursor = end;
  }
  sentence.append(characters.slice(cursor).join(""));
  column.append(element("h3", title), sentence);
  return column;
}

function render(result) {
  const card = element("article", undefined, "panel");
  const comparison = element("div", undefined, "comparison");
  comparison.append(sentenceColumn(result, "original", "Original"),
                    sentenceColumn(result, "corrected", "Corrected"));
  card.append(comparison);
  if (!result.errors.length) {
    card.append(element("p", "No grammar edits suggested.", "no-edits"));
    return card;
  }
  const notes = element("ul", undefined, "notes");
  for (const edit of result.errors) {
    const item = element("li");
    const suggestion = edit.replacement ? `→ “${edit.replacement.trim()}”` : "→ remove";
    item.append(element("strong", edit.category),
                ` · “${edit.original.trim()}” ${suggestion}. ${edit.explanation}`);
    notes.append(item);
  }
  card.append(notes);
  return card;
}

source.addEventListener("input", updateCount);
document.querySelector("#clear").addEventListener("click", () => {
  activeRequest?.abort();
  activeRequest = undefined;
  submit.disabled = false;
  source.value = "";
  updateCount();
  results.hidden = true;
  cards.replaceChildren();
  showStatus("");
  source.focus();
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  results.hidden = true;
  const text = source.value;
  if (!text.trim()) {
    showStatus("Enter at least one sentence.", true);
    source.focus();
    return;
  }
  const controller = new AbortController();
  activeRequest = controller;
  submit.disabled = true;
  showStatus("Checking grammar…");
  try {
    const response = await fetch(form.action, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({text}),
      signal: controller.signal,
    });
    const data = await response.json().catch(() => null);
    if (activeRequest !== controller) return;
    if (!response.ok) {
      showStatus(data?.error || "The server could not check this text.", true);
      return;
    }
    if (!Array.isArray(data?.results)) throw new Error("Invalid response");
    cards.replaceChildren(...data.results.map(render));
    results.hidden = false;
    const edits = data.results.reduce((total, row) => total + row.errors.length, 0);
    showStatus(`${edits} suggested ${edits === 1 ? "edit" : "edits"} across ${data.results.length} ${data.results.length === 1 ? "sentence" : "sentences"}.`);
  } catch (error) {
    if (activeRequest === controller) {
      showStatus(error instanceof TypeError && error.message === "Failed to fetch"
        ? "Could not connect to the grammar checker." : "Could not complete the grammar check. Try again.", true);
    }
  } finally {
    if (activeRequest === controller) {
      activeRequest = undefined;
      submit.disabled = false;
    }
  }
});
