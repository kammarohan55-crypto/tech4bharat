// Layout problems a farmer would see on a small phone, found from the rendered page (runs inside the browser
// via page.evaluate, so it must stay self-contained):
// - wider than the screen;
// - a control a thumb cannot hit (under 44 px tall);
// - two pieces of text drawn on top of each other;
// - text cut off (hidden overflow);
// - text touching or crossing the edge of its button or link (boxes with a visible edge only).
// Content of closed <details> panels and the map tiles are skipped (not drawn / clipped by the map).
export function layoutIssues(): string[] {
  const out: string[] = [];
  const hiddenPanel = (el: Element) => {
    let d = el.closest("details");
    while (d) {
      const summary = d.querySelector(":scope > summary");
      if (!d.open && !(summary && summary.contains(el))) return true;
      d = d.parentElement ? d.parentElement.closest("details") : null;
    }
    return false;
  };
  const shown = (el: Element) => {
    const r = el.getBoundingClientRect();
    const s = getComputedStyle(el);
    return r.width > 1 && r.height > 1 && s.visibility !== "hidden" && s.display !== "none" && !hiddenPanel(el) && !el.closest(".leaflet-container");
  };
  const ownText = (el: Element) => [...el.childNodes].some((n) => n.nodeType === 3 && (n.textContent ?? "").trim());
  const textBox = (el: Element) => {
    const range = document.createRange();
    range.selectNodeContents(el);
    const rs = [...range.getClientRects()].filter((r) => r.width > 0 && r.height > 0);
    if (!rs.length) return null;
    return { left: Math.min(...rs.map((r) => r.left)), right: Math.max(...rs.map((r) => r.right)), top: Math.min(...rs.map((r) => r.top)), bottom: Math.max(...rs.map((r) => r.bottom)) };
  };
  const name = (el: Element) => (el.textContent || el.getAttribute("aria-label") || el.tagName).trim().replace(/\s+/g, " ").slice(0, 40);

  if (document.documentElement.scrollWidth > window.innerWidth + 1) out.push(`page is ${document.documentElement.scrollWidth}px wide`);

  for (const el of document.querySelectorAll("button, select, summary, input:not([type=checkbox]):not([type=file])")) {
    const r = el.getBoundingClientRect();
    if (shown(el) && r.height < 43.5) out.push(`small control "${name(el)}" ${Math.round(r.height)}px`);
  }

  const texts = [...document.querySelectorAll("header *, main *")]
    .filter((el) => shown(el) && (ownText(el) || el.tagName === "text"))
    .map((el) => [el, el.tagName === "text" ? el.getBoundingClientRect() : textBox(el)] as const)
    .filter(([, r]) => r !== null);
  for (let i = 0; i < texts.length; i++) {
    for (let j = i + 1; j < texts.length; j++) {
      const [a, ra] = texts[i], [b, rb] = texts[j];
      if (a.contains(b) || b.contains(a)) continue;
      const w = Math.min(ra!.right, rb!.right) - Math.max(ra!.left, rb!.left);
      const h = Math.min(ra!.bottom, rb!.bottom) - Math.max(ra!.top, rb!.top);
      if (w > 2 && h > 2) out.push(`text on text "${name(a)}" × "${name(b)}"`);
    }
  }

  for (const el of document.querySelectorAll("main *")) {
    if (shown(el) && ownText(el) && getComputedStyle(el).overflow !== "visible" && el.scrollWidth > el.clientWidth + 1) out.push(`cut off "${name(el)}"`);
  }

  // Only boxes the farmer can see (a border, ring or own background): plain text links have no edge to touch.
  const framed = (el: Element) => {
    const s = getComputedStyle(el);
    return parseFloat(s.borderTopWidth) > 0 || s.boxShadow !== "none" || s.backgroundColor !== "rgba(0, 0, 0, 0)";
  };
  for (const el of document.querySelectorAll("header button, main button, main summary, main a")) {
    if (!shown(el) || !framed(el) || (el.tagName === "A" && getComputedStyle(el).display === "inline")) continue;
    const r = el.getBoundingClientRect(), t = textBox(el);
    if (t && (t.top < r.top + 3 || t.bottom > r.bottom - 3 || t.left < r.left + 3 || t.right > r.right - 3)) out.push(`text touches the edge of "${name(el)}"`);
  }
  return [...new Set(out)];
}
