export const STICKERS = { party: "🎉", heart: "❤️", fire: "🔥", clap: "👏", laugh: "😂", star: "🌟" };

// What people typed only ever goes through textContent, so markup in a
// shoutout is shown as text and never runs.
function line(className, text) {
  const element = document.createElement("p");
  element.className = className;
  element.textContent = text;
  return element;
}

export function shoutoutParts({ name, message, sticker }) {
  const parts = [line("shoutout-message", message), line("shoutout-name", name)];
  for (const part of parts) part.dir = "auto";
  if (STICKERS[sticker]) {
    const stamp = line("shoutout-sticker", STICKERS[sticker]);
    stamp.setAttribute("aria-hidden", "true");
    parts.unshift(stamp);
  }
  return parts;
}

export function countText(total) {
  if (total === 0) return "No shoutouts yet";
  return `${total.toLocaleString("en")} ${total === 1 ? "shoutout" : "shoutouts"}`;
}
