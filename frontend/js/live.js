// Keeps a page in step with the server.
//
// Each time the stream opens, load() fetches the current list. Events that
// arrive while it is loading are held and applied afterwards, so nothing is
// missed or shown twice, however often the connection drops.

const QUIET_LIMIT_MS = 40_000; // the server pings every 15 seconds
const RETRY_MS = [500, 1000, 2000, 4000, 8000];

export async function getShoutouts(query = "") {
  const response = await fetch(`/api/shoutouts${query}`, { cache: "no-store" });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}

export function followWall({ load, onCreated, onDeleted, onStatus }) {
  let source = null;
  let held = null; // events waiting for load(), or null once it has finished
  let failures = 0;
  let retryTimer = 0;
  let lastHeard = Date.now();

  function apply(event) {
    if (event.type === "created") onCreated(event.data.shoutout, event.data.total);
    else onDeleted(event.data.id, event.data.total);
  }

  function open() {
    clearTimeout(retryTimer);
    source?.close();
    const current = new EventSource("/api/stream");
    source = current;
    held = [];
    lastHeard = Date.now();

    current.addEventListener("ready", async () => {
      lastHeard = Date.now();
      try {
        await load();
      } catch {
        if (current === source) retry();
        return;
      }
      if (current !== source) return;
      const waiting = held;
      held = null;
      failures = 0;
      waiting.forEach(apply);
      onStatus("live");
    });
    current.addEventListener("ping", () => {
      lastHeard = Date.now();
    });
    for (const type of ["created", "deleted"]) {
      current.addEventListener(type, (message) => {
        lastHeard = Date.now();
        const event = { type, data: JSON.parse(message.data) };
        if (held) held.push(event);
        else apply(event);
      });
    }
    // EventSource gives up for good on an HTTP error, such as a 502 while the
    // app is being redeployed, so reconnecting is done here instead.
    current.onerror = () => {
      if (current === source) retry();
    };
  }

  function retry() {
    source.close();
    onStatus("reconnecting");
    const delay = RETRY_MS[Math.min(failures, RETRY_MS.length - 1)];
    failures += 1;
    clearTimeout(retryTimer);
    retryTimer = setTimeout(open, delay * (0.75 + Math.random() / 2));
  }

  // A phone that slept or changed network can hold a dead connection open.
  function checkQuiet(limit) {
    if (source.readyState !== EventSource.CLOSED && Date.now() - lastHeard > limit) {
      onStatus("reconnecting");
      open();
    }
  }
  setInterval(() => checkQuiet(QUIET_LIMIT_MS), 5000);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) checkQuiet(20_000);
  });
  window.addEventListener("online", open);
  window.addEventListener("offline", () => onStatus("reconnecting"));

  onStatus("connecting");
  open();
}

const STATUS_TEXT = { connecting: "Connecting", live: "Live", reconnecting: "Reconnecting" };

export function showStatus(element, state) {
  element.dataset.state = state;
  element.textContent = STATUS_TEXT[state];
}
