import { countText, shoutoutParts } from "./card.js";
import { followWall, getShoutouts, showStatus } from "./live.js";

const PAGE_SIZE = 50;
const KEY = "shoutout-admin-token";
const byId = (id) => document.getElementById(id);
const list = byId("list");
let nextBefore = null;
let following = false;

const PROBLEMS = {
  401: "That token isn’t right. Check it and try again.",
  403: "Admin is turned off on this server. Set ADMIN_TOKEN there to use this page.",
  429: "Too many wrong tokens. Wait a few seconds and try again.",
};
const problemFor = (status) => PROBLEMS[status] ?? "Couldn’t reach the server. Try again in a few seconds.";

// The token travels in a header and lives in this tab only, never in a URL.
// Returns the HTTP status, or 0 when the server could not be reached.
async function ask(method, path, token = sessionStorage.getItem(KEY)) {
  if (!/^[\x21-\x7e]+$/.test(token ?? "")) return 401; // cannot be sent in a header
  try {
    const headers = { Authorization: `Bearer ${token}` };
    return (await fetch(`/api/admin/${path}`, { method, headers })).status;
  } catch {
    return 0;
  }
}

function show(id, text) {
  byId(id).textContent = text;
  byId(id).hidden = !text;
}

async function signIn(token) {
  const status = await ask("GET", "session", token);
  if (status !== 204) {
    if (status === 401) sessionStorage.removeItem(KEY);
    show("sign-in-error", problemFor(status));
    byId("token").focus();
    return;
  }
  sessionStorage.setItem(KEY, token);
  byId("token").value = "";
  show("sign-in-error", "");
  byId("sign-in").hidden = true;
  byId("manage").hidden = false;
  if (!following) follow();
  following = true;
}

function signOut(reason = "") {
  sessionStorage.removeItem(KEY);
  byId("manage").hidden = true;
  byId("sign-in").hidden = false;
  show("sign-in-error", reason);
  byId("token").focus();
}

byId("sign-in").addEventListener("submit", (event) => {
  event.preventDefault();
  signIn(byId("token").value.trim());
});
byId("sign-out").addEventListener("click", () => signOut());

function button(text, className, onClick) {
  const element = document.createElement("button");
  element.type = "button";
  element.className = className;
  element.textContent = text;
  element.addEventListener("click", onClick);
  return element;
}

function row(shoutout) {
  const element = document.createElement("li");
  element.className = "row";
  element.dataset.id = shoutout.id;
  element.dataset.paper = shoutout.paper;

  const text = document.createElement("div");
  const time = document.createElement("time");
  time.dateTime = shoutout.created_at;
  time.textContent = new Date(shoutout.created_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
  text.append(...shoutoutParts(shoutout), time);

  const actions = document.createElement("div");
  actions.className = "actions";
  const start = button("Delete", "outline", () => {
    actions.replaceChildren(confirm, keep);
    keep.focus();
  });
  start.setAttribute("aria-label", `Delete the shoutout from ${shoutout.name}`);
  const keep = button("Keep", "outline", () => {
    actions.replaceChildren(start);
    start.focus();
  });
  const confirm = button("Delete for good", "confirm", async () => {
    confirm.disabled = true;
    const status = await ask("DELETE", `shoutouts/${shoutout.id}`);
    confirm.disabled = false;
    if (status === 204 || status === 404) {
      show("notice", "");
      element.remove();
    } else if (status === 401 || status === 403) {
      signOut(problemFor(status));
    } else {
      show("notice", problemFor(status));
    }
  });
  actions.append(start);
  element.append(text, actions);
  return element;
}

const find = (id) => list.querySelector(`[data-id="${Number(id)}"]`);

function setPage(page) {
  nextBefore = page.next_before;
  byId("older").hidden = nextBefore === null;
}

byId("older").addEventListener("click", async () => {
  try {
    const page = await getShoutouts(`?limit=${PAGE_SIZE}&before=${nextBefore}`);
    list.append(...page.items.filter(({ id }) => !find(id)).map(row));
    setPage(page);
    show("notice", "");
  } catch {
    show("notice", problemFor(0));
  }
});

function follow() {
  followWall({
    async load() {
      const page = await getShoutouts(`?limit=${PAGE_SIZE}`);
      list.replaceChildren(...page.items.map(row));
      byId("count").textContent = countText(page.total);
      setPage(page);
    },
    onCreated(shoutout, total) {
      if (!find(shoutout.id)) list.prepend(row(shoutout));
      byId("count").textContent = countText(total);
    },
    onDeleted(id, total) {
      find(id)?.remove();
      byId("count").textContent = countText(total);
    },
    onStatus: (state) => showStatus(byId("status"), state),
  });
}

const saved = sessionStorage.getItem(KEY);
if (saved) signIn(saved);
