import { STICKERS, countText, shoutoutParts } from "./card.js";
import { followWall, getShoutouts, showStatus } from "./live.js";

const PAGE_SIZE = 20;
const SEND_TIMEOUT_MS = 15_000;
const byId = (id) => document.getElementById(id);
const form = byId("form");
const send = byId("send");

// --- The form

const FIELDS = {
  message: {
    limit: 200,
    required: "Write your shoutout first.",
    too_long: "That’s too long. Keep it to 200 characters.",
  },
  name: {
    limit: 40,
    required: "Add your name so they know who it’s from.",
    too_long: "That’s too long. Keep it to 40 characters.",
  },
};

for (const [value, emoji] of Object.entries(STICKERS)) {
  const label = document.createElement("label");
  label.className = "sticker";
  const input = document.createElement("input");
  input.type = "checkbox";
  input.name = "sticker";
  input.value = value;
  input.className = "visually-hidden";
  input.setAttribute("aria-label", value);
  label.append(input, emoji);
  byId("stickers").append(label);
}

// Checkboxes that allow one at a time, so a sticker can also be taken off again.
byId("stickers").addEventListener("change", ({ target }) => {
  for (const input of form.querySelectorAll("[name=sticker]")) {
    if (input !== target) input.checked = false;
  }
});

function pickPaper(value) {
  form.elements.paper.value = value;
  form.dataset.paper = value;
}

form.addEventListener("change", () => pickPaper(form.elements.paper.value));

// Counts characters the way the server does: an emoji code point is one, and
// spaces that will be trimmed are none.
const tidy = (text) => text.normalize("NFC").trim().replace(/\s+/g, " ");
const lengthOf = (text) => [...tidy(text)].length;

function showLeft(field) {
  const left = FIELDS[field].limit - lengthOf(form.elements[field].value);
  const element = byId(`${field}-left`);
  // The name limit only matters when someone gets near it.
  element.textContent = field === "name" && left > 10 ? "" : left < 0 ? `${-left} over` : `${left} left`;
  element.toggleAttribute("data-over", left < 0);
}

function setError(field, code) {
  const text = code ? (FIELDS[field][code] ?? "Check this and try again.") : "";
  const element = byId(`${field}-error`);
  element.textContent = text;
  element.hidden = !text;
  form.elements[field].setAttribute("aria-invalid", String(Boolean(text)));
}

for (const field of Object.keys(FIELDS)) {
  form.elements[field].addEventListener("input", () => {
    showLeft(field);
    setError(field, null);
  });
  showLeft(field);
}

function showErrors(errors) {
  for (const field of Object.keys(FIELDS)) setError(field, errors[field]);
  const first = Object.keys(FIELDS).find((field) => errors[field]);
  if (first) form.elements[first].focus();
  return Boolean(first);
}

function check() {
  const errors = {};
  for (const [field, { limit }] of Object.entries(FIELDS)) {
    const length = lengthOf(form.elements[field].value);
    if (length === 0) errors[field] = "required";
    else if (length > limit) errors[field] = "too_long";
  }
  return errors;
}

function showProblem(text) {
  byId("problem").textContent = text;
  byId("problem").hidden = !text;
}

// aria-disabled instead of disabled keeps keyboard focus on the button.
let busy = false;
function setBusy(text) {
  busy = Boolean(text);
  send.setAttribute("aria-disabled", String(busy));
  send.textContent = text || "Put it on the wall";
}

function waitOut(seconds) {
  showProblem("Lots of shoutouts are coming from your network. Yours is still here, so send it in a moment.");
  const until = Date.now() + seconds * 1000;
  (function tick() {
    const left = Math.ceil((until - Date.now()) / 1000);
    if (left <= 0) {
      showProblem("");
      return setBusy("");
    }
    setBusy(`Try again in ${left}s`);
    setTimeout(tick, 250);
  })();
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (busy) return;
  showProblem("");
  if (showErrors(check())) return;

  setBusy("Putting it up…");
  const sticker = form.querySelector("[name=sticker]:checked")?.value ?? "";
  const abort = new AbortController();
  const timer = setTimeout(() => abort.abort(), SEND_TIMEOUT_MS);
  let response;
  let body;
  try {
    response = await fetch("/api/shoutouts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: tidy(form.elements.name.value),
        message: tidy(form.elements.message.value),
        paper: form.elements.paper.value,
        sticker,
      }),
      signal: abort.signal,
    });
    body = await response.json().catch(() => ({}));
  } catch {
    setBusy("");
    showProblem(
      navigator.onLine
        ? "Couldn’t reach the wall. Check your connection and send it again. Your shoutout is still here."
        : "You’re offline. Your shoutout is still here, so send it when you’re back online.",
    );
    return;
  } finally {
    clearTimeout(timer);
  }

  if (response.status === 201) {
    setBusy("");
    add(body);
    showDone(body);
  } else if (response.status === 429) {
    waitOut(body.retry_after || 5);
  } else {
    setBusy("");
    if (response.status === 422 && showErrors(body.fields ?? {})) return;
    showProblem("The wall couldn’t save that. Your shoutout is still here, so try again in a few seconds.");
  }
});

function showDone(shoutout) {
  const card = byId("done-card");
  card.dataset.paper = shoutout.paper;
  card.replaceChildren(...shoutoutParts(shoutout));
  form.hidden = true;
  byId("done").hidden = false;
  byId("done-title").focus({ preventScroll: true });
  window.scrollTo({ top: 0 });
}

byId("again").addEventListener("click", () => {
  form.elements.message.value = "";
  for (const input of form.querySelectorAll("[name=sticker]")) input.checked = false;
  showLeft("message");
  randomPaper();
  byId("done").hidden = true;
  form.hidden = false;
  form.elements.message.focus();
});

// Starting on a random colour keeps the wall mixed when nobody picks one.
function randomPaper() {
  const papers = [...form.elements.paper].map((input) => input.value);
  pickPaper(papers[Math.floor(Math.random() * papers.length)]);
}
randomPaper();

// --- Recent shoutouts

const list = byId("list");
let nextBefore = null;

function item(shoutout) {
  const element = document.createElement("li");
  element.className = "paper card";
  element.dataset.id = shoutout.id;
  element.dataset.paper = shoutout.paper;
  element.append(...shoutoutParts(shoutout));
  return element;
}

const find = (id) => list.querySelector(`[data-id="${Number(id)}"]`);

function setTotal(total) {
  byId("count").textContent = total ? countText(total) : "";
  byId("empty").hidden = total > 0;
}

// Your own post arrives twice, as the reply and as an event; it is added once.
function add(shoutout) {
  if (find(shoutout.id)) return;
  const after = [...list.children].find((child) => Number(child.dataset.id) < shoutout.id);
  list.insertBefore(item(shoutout), after ?? null);
}

function showOlderButton(before) {
  nextBefore = before;
  byId("older").hidden = before === null;
}

byId("older").addEventListener("click", async () => {
  const button = byId("older");
  button.disabled = true;
  try {
    const page = await getShoutouts(`?limit=${PAGE_SIZE}&before=${nextBefore}`);
    page.items.forEach(add);
    showOlderButton(page.next_before);
    button.textContent = "Show older shoutouts";
  } catch {
    button.textContent = "Couldn’t load them. Try again";
  }
  button.disabled = false;
});

followWall({
  async load() {
    const page = await getShoutouts(`?limit=${PAGE_SIZE}`);
    list.replaceChildren(...page.items.map(item));
    showOlderButton(page.next_before);
    setTotal(page.total);
  },
  onCreated(shoutout, total) {
    add(shoutout);
    setTotal(total);
  },
  onDeleted(id, total) {
    find(id)?.remove();
    setTotal(total);
  },
  onStatus: (state) => showStatus(byId("status"), state),
});
