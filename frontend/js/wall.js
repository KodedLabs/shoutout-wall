import { countText, shoutoutParts } from "./card.js";
import { followWall, getShoutouts, showStatus } from "./live.js";

const byId = (id) => document.getElementById(id);
const stage = byId("stage");
const cards = byId("cards");
const calm = matchMedia("(prefers-reduced-motion: reduce)");

// Ten is as many as stay readable across a room at 1080p. Older shoutouts make
// way for new ones and are still listed on the posting page.
const MAX_HUNG = 10;
const KEEP = 30; // spares, so a deleted card can be replaced at once

let shoutouts = []; // newest first
let total = 0;
const hung = new Map(); // id -> element
const removed = new Set(); // ids deleted since the page opened

byId("address").textContent = location.host;
document.title = `Shoutout Wall on ${location.host}`;

// --- Layout

function gridFor(count, width) {
  if (width < 560) return { columns: 1, rows: count };
  if (width < 900) return { columns: 2, rows: Math.ceil(count / 2) };
  if (count <= 3) return { columns: count, rows: 1 };
  if (count <= 8) return { columns: Math.ceil(count / 2), rows: 2 };
  return { columns: 5, rows: 2 };
}

// How far a string hangs down at x, where x goes from 0 to 1 across the stage.
const sagAt = (x, sag) => 4 * sag * x * (1 - x);

function drawStrings(rows, rowHeight, width, sag, top) {
  const svgs = Array.from({ length: rows }, (_, row) => {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", "string");
    svg.setAttribute("height", String(sag + 4));
    svg.style.top = `${top + row * rowHeight}px`;
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", `M0 0Q${width / 2} ${sag * 2} ${width} 0`);
    svg.append(path);
    return svg;
  });
  byId("strings").replaceChildren(...svgs);
}

// Uses the largest type that fits, so a short shoutout fills its card.
function fit(element, width, height, largest) {
  const paper = element.firstElementChild;
  const smallest = 16;
  element.style.width = `${width}px`;
  paper.style.minHeight = "0";

  const largestThatFits = () => {
    let low = smallest;
    let high = Math.max(smallest, Math.floor(largest));
    const fits = (size) => {
      paper.style.fontSize = `${size}px`;
      return (
        paper.offsetHeight <= height &&
        [...paper.children].every((child) => child.scrollWidth <= child.clientWidth)
      );
    };
    if (!fits(low)) return 0;
    while (low < high) {
      const middle = Math.ceil((low + high) / 2);
      if (fits(middle)) low = middle;
      else high = middle - 1;
    }
    return low;
  };

  element.classList.add("fitting");
  let size = largestThatFits();
  // A word too long for its card, or one that would force tiny type, is broken.
  if (size < largest * 0.5) {
    element.classList.remove("fitting");
    size = largestThatFits() || smallest;
  }
  paper.style.fontSize = `${size}px`;
  paper.style.minHeight = `${Math.round(height * 0.62)}px`;
}

function promptCard() {
  const element = document.createElement("li");
  element.className = "hung";
  const paper = document.createElement("div");
  paper.className = "paper";
  paper.dataset.paper = "lemon";
  paper.append(
    ...shoutoutParts({ message: "This spot is saved for the first shoutout.", name: `Post it at ${location.host}` }),
  );
  element.append(paper);
  return element;
}

function hang(shoutout) {
  const element = document.createElement("li");
  element.className = "hung";
  const paper = document.createElement("div");
  paper.className = "paper";
  paper.dataset.paper = shoutout.paper;
  paper.append(...shoutoutParts(shoutout));
  element.append(paper);
  return element;
}

// Hangs the newest shoutouts and slides cards that were already up to their new
// places. `arrived` is the id of a card that should drop in.
function render(arrived = null) {
  byId("count").textContent = countText(total);
  const width = stage.clientWidth;
  const wide = width >= 900;
  const shown = shoutouts.slice(0, MAX_HUNG);
  const items = shown.length ? shown : [{ id: "prompt" }];

  const { columns, rows } = gridFor(items.length, width);
  const top = 34;
  const stageHeight = wide ? stage.clientHeight : 0;
  const rowHeight = wide ? (stageHeight - top) / rows : 290;
  const sag = wide ? Math.min(46, width * 0.024) : 12;
  const cellWidth = width / columns;
  const gap = wide ? Math.max(28, width * 0.02) : 28;
  const cardWidth = Math.min(cellWidth - gap, width * (wide ? 0.5 : 1));
  const cardHeight = rowHeight - sag - (wide ? 16 : 50);
  const largest = Math.min(wide ? width * 0.048 : 34, cardHeight * 0.2, cardWidth * 0.16);

  if (!wide) stage.style.height = `${top + rows * rowHeight}px`;
  else stage.style.height = "";
  drawStrings(rows, rowHeight, width, sag, top);

  const before = new Map();
  for (const [id, element] of hung) before.set(id, element.getBoundingClientRect());

  const keep = new Set(items.map((item) => item.id));
  for (const [id, element] of hung) {
    if (!keep.has(id)) {
      element.remove();
      hung.delete(id);
    }
  }

  items.forEach((item, index) => {
    let element = hung.get(item.id);
    if (!element) {
      element = item.id === "prompt" ? promptCard() : hang(item);
      hung.set(item.id, element);
    }
    cards.append(element); // keeps reading order newest first
    for (const animation of element.getAnimations()) animation.cancel();
    fit(element, cardWidth, cardHeight, largest);

    const column = index % columns;
    const row = Math.floor(index / columns);
    // A last row that is not full is centred on its string.
    const inRow = Math.min(columns, items.length - row * columns);
    const centre = (column + 0.5 + (columns - inRow) / 2) / columns;
    const x = centre * width - cardWidth / 2;
    const y = top + row * rowHeight + sagAt(centre, sag);
    // Cards lean with the slope of the string, plus a little of their own.
    const lean = (0.5 - centre) * 2.4 + (item.id === "prompt" ? 0 : ((item.id * 7) % 5) * 0.3 - 0.6);
    const place = `translate(${x}px, ${y}px) rotate(${lean}deg)`;
    element.style.transform = place;
    element.style.zIndex = item.id === arrived ? "2" : "";

    if (item.id === arrived) dropIn(element, x, y, lean);
    else if (before.has(item.id)) slide(element, before.get(item.id), place);
  });
}

function slide(element, from, place) {
  if (calm.matches) return;
  const to = element.getBoundingClientRect();
  const x = from.left + from.width / 2 - (to.left + to.width / 2);
  const y = from.top - to.top;
  if (Math.abs(x) < 1 && Math.abs(y) < 1) return;
  element.animate([{ transform: `translate(${x}px, ${y}px) ${place}` }, { transform: place }], {
    duration: 650,
    easing: "cubic-bezier(0.3, 0, 0.1, 1)",
  });
}

function dropIn(element, x, y, lean) {
  if (calm.matches) {
    element.animate([{ opacity: 0 }, { opacity: 1 }], 400);
    return;
  }
  const at = (dy, angle) => `translate(${x}px, ${y + dy}px) rotate(${lean + angle}deg)`;
  const fall = -(y + element.offsetHeight + 260);
  element.animate(
    [
      { transform: at(fall, -10), easing: "cubic-bezier(0.4, 0, 0.9, 0.7)" },
      { transform: at(14, 9), offset: 0.3, easing: "ease-out" },
      { transform: at(0, -7), offset: 0.48, easing: "ease-in-out" },
      { transform: at(0, 4), offset: 0.66, easing: "ease-in-out" },
      { transform: at(0, -2), offset: 0.83, easing: "ease-in-out" },
      { transform: at(0, 0) },
    ],
    1500,
  );
}

async function takeDown(element) {
  element.style.zIndex = "2";
  const { transform } = element.style;
  const frames = calm.matches
    ? [{ opacity: 1 }, { opacity: 0 }]
    : [{ transform }, { transform: `translateY(110vh) ${transform} rotate(14deg)` }];
  await element.animate(frames, { duration: 450, easing: "ease-in", fill: "forwards" }).finished.catch(() => {});
}

// --- Live updates

// Fetches only older shoutouts, so one that arrives meanwhile is not overwritten.
async function refill() {
  const last = shoutouts.at(-1);
  const page = await getShoutouts(`?limit=${KEEP}${last ? `&before=${last.id}` : ""}`);
  const known = new Set(shoutouts.map(({ id }) => id));
  const older = page.items.filter(({ id }) => !known.has(id) && !removed.has(id));
  shoutouts = [...shoutouts, ...older].sort((a, b) => b.id - a.id).slice(0, KEEP);
}

async function load() {
  const page = await getShoutouts(`?limit=${KEEP}`);
  shoutouts = page.items;
  total = page.total;
  render();
}

followWall({
  load,
  onCreated(shoutout, newTotal) {
    total = newTotal;
    if (shoutouts.some(({ id }) => id === shoutout.id)) return;
    shoutouts = [shoutout, ...shoutouts].slice(0, KEEP);
    render(shoutout.id);
    byId("announce").textContent = `${shoutout.name}: ${shoutout.message}`;
  },
  async onDeleted(id, newTotal) {
    total = newTotal;
    removed.add(id);
    byId("count").textContent = countText(total);
    shoutouts = shoutouts.filter((shoutout) => shoutout.id !== id);
    const element = hung.get(id);
    if (element) await takeDown(element);
    // After many deletes the spares run out; fetch more to fill the wall.
    if (shoutouts.length < MAX_HUNG && total > shoutouts.length) await refill().catch(() => {});
    render();
  },
  onStatus: (state) => showStatus(byId("status"), state),
});

let resizing = 0;
addEventListener("resize", () => {
  cancelAnimationFrame(resizing);
  resizing = requestAnimationFrame(() => render());
});
document.fonts.ready.then(() => hung.size && render());
